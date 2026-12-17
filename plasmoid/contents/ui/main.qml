import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground

    preferredRepresentation: (Plasmoid.formFactor === PlasmaCore.Types.Horizontal || Plasmoid.formFactor === PlasmaCore.Types.Vertical)
        ? compactRepresentation
        : fullRepresentation

    readonly property string apiUrl: "http://127.0.0.1:8090"

    // Colors inspired by the dark system card
    readonly property color bgCard: "#eb1a1b24"
    readonly property color bgTile: "#cc232430"
    readonly property color bgPill: "#2c2d3b"
    readonly property color borderSubtle: "#33ffffff"
    readonly property color borderCard: "#26ffffff"
    readonly property color textMain: "#f0f1f5"
    readonly property color textDim: "#9da0b0"
    readonly property color textFaint: "#787b8c"
    readonly property color cpuColor: "#b996ff"
    readonly property color gpuColor: "#5fc48a"
    readonly property color memColor: "#a985f5"
    readonly property color diskColor: "#e3b363"
    readonly property color dangerColor: "#ff8c94"
    readonly property color warnColor: "#ffd76a"
    readonly property color blueColor: "#8ab8ff"

    property bool connected: false
    property bool actionBusy: false
    property string statusToast: ""

    property string uptime: "—"
    property string cpuName: "CPU"
    property real cpuPct: 0
    property var cpuTemp: null
    property real load1m: 0
    property real ramUsed: 0
    property real ramTotal: 0

    property string gpuName: "GPU"
    property real gpuPct: 0
    property var gpuTemp: null
    property var gpuPower: null
    property real vramUsedGb: 0
    property real vramTotalGb: 0

    property real diskUsedGb: 0
    property real diskTotalGb: 0
    property real diskPct: 0
    property var diskTemp: null

    property var cpuHistory: []
    property var gpuHistory: []
    property var modelsList: []
    property string activeModelId: ""

    function fetchStats() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", apiUrl + "/api/stats");
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE) return;
            if (xhr.status === 200) {
                try {
                    var d = JSON.parse(xhr.responseText);
                    root.connected = true;
                    root.cpuPct = Number(d.cpu || 0);
                    if (d.mem) {
                        root.ramUsed = Number(d.mem.used || 0);
                        root.ramTotal = Number(d.mem.total || 0);
                    }
                    if (d.gpu && d.gpu.length > 0) {
                        var g = d.gpu[0];
                        root.gpuName = (g.name || "GPU").replace("AMD ", "");
                        root.gpuPct = Number(g.util || 0);
                        root.vramUsedGb = Number(g.mem_used || 0) / 1024.0;
                        root.vramTotalGb = Number(g.mem_total || 0) / 1024.0;
                    }
                    if (d.system) {
                        root.uptime = d.system.uptime || "—";
                        root.cpuName = d.system.cpu_name || "CPU";
                        root.cpuTemp = d.system.cpu_temp;
                        root.load1m = Number(d.system.load_1m || 0);
                        root.gpuTemp = d.system.gpu_temp;
                        root.gpuPower = d.system.gpu_power_w;
                        if (d.system.disk) {
                            root.diskUsedGb = Number(d.system.disk.used_gb || 0);
                            root.diskTotalGb = Number(d.system.disk.total_gb || 0);
                            root.diskPct = Number(d.system.disk.pct || 0);
                            root.diskTemp = d.system.disk.temp;
                        }
                        if (d.system.history) {
                            root.cpuHistory = d.system.history.cpu || [];
                            root.gpuHistory = d.system.history.gpu || [];
                        }
                    }
                    root.modelsList = d.models || [];
                    root.activeModelId = d.active_model || "";
                } catch (e) {
                    root.connected = false;
                }
            } else {
                root.connected = false;
            }
        };
        xhr.send();
    }

    function modelAction(modelId, action) {
        if (actionBusy) return;
        actionBusy = true;
        statusToast = (action === "start" ? "Cargando " : action === "stop" ? "Descargando " : action === "restart" ? "Recargando " : "Actualizando precarga de ") + modelId + "…";
        var xhr = new XMLHttpRequest();
        xhr.open("POST", apiUrl + "/api/model/" + encodeURIComponent(modelId) + "/" + action);
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE) return;
            try {
                var res = JSON.parse(xhr.responseText);
                statusToast = res.msg || "Hecho";
            } catch (e) {
                statusToast = "Error de conexión con " + apiUrl;
            }
            actionBusy = false;
            fetchStats();
            toastClearTimer.restart();
        };
        xhr.send();
    }

    Timer {
        id: pollTimer
        interval: 3000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: root.fetchStats()
    }

    Timer {
        id: toastClearTimer
        interval: 4000
        onTriggered: root.statusToast = ""
    }

    // ---- Compact Representation (for Plasma Panel) ----
    compactRepresentation: MouseArea {
        id: compactArea
        Layout.minimumWidth: compactRow.implicitWidth + 20
        Layout.preferredWidth: compactRow.implicitWidth + 20
        Layout.maximumWidth: compactRow.implicitWidth + 24
        Layout.minimumHeight: 26
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.expanded = !root.expanded

        Rectangle {
            anchors.fill: parent
            anchors.margins: 2
            radius: 10
            color: compactArea.containsMouse ? "#cc272936" : "#b31c1d27"
            border.width: 1
            border.color: root.expanded ? "#55b996ff" : "#28ffffff"
        }

        RowLayout {
            id: compactRow
            anchors.centerIn: parent
            spacing: 8
            Rectangle {
                implicitWidth: 8; implicitHeight: 8; radius: 4
                color: !root.connected ? root.dangerColor
                     : root.activeModelId ? root.gpuColor
                     : root.textFaint
            }
            Controls.Label {
                text: root.activeModelId ? root.activeModelId : (root.connected ? "LLM idle" : "LLM Off")
                color: root.textMain
                font.pixelSize: 12
                font.weight: Font.DemiBold
            }
            Controls.Label {
                visible: root.vramTotalGb > 0
                text: "VRAM " + root.vramUsedGb.toFixed(1) + "G"
                color: root.memColor
                font.pixelSize: 11
            }
            Controls.Label {
                visible: root.connected
                text: "CPU " + Math.round(root.cpuPct) + "%"
                color: root.cpuColor
                font.pixelSize: 11
            }
            Controls.Label {
                visible: root.connected
                text: "GPU " + Math.round(root.gpuPct) + "%"
                color: root.gpuColor
                font.pixelSize: 11
            }
        }
    }

    // ---- Reusable Gauge Ring ----
    component RingGauge: Canvas {
        id: ring
        property real value: 0
        property color arcColor: root.cpuColor
        width: 74
        height: 74
        onValueChanged: requestPaint()
        onArcColorChanged: requestPaint()

        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            var cx = width / 2;
            var cy = height / 2;
            var r = Math.min(cx, cy) - 7;
            var lw = 8;

            ctx.lineWidth = lw;
            ctx.lineCap = "round";
            ctx.strokeStyle = "#2d2f3c";
            ctx.beginPath();
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            ctx.stroke();

            var clamped = Math.max(0, Math.min(100, value));
            if (clamped > 0.5) {
                var start = -Math.PI / 2;
                var end = start + (Math.PI * 2 * (clamped / 100.0));
                ctx.strokeStyle = arcColor;
                ctx.beginPath();
                ctx.arc(cx, cy, r, start, end);
                ctx.stroke();
            }
        }

        Row {
            anchors.centerIn: parent
            spacing: 1
            Controls.Label {
                text: Math.round(ring.value)
                color: root.textMain
                font.pixelSize: 18
                font.weight: Font.Bold
                anchors.baseline: pctLabel.baseline
            }
            Controls.Label {
                id: pctLabel
                text: "%"
                color: root.textDim
                font.pixelSize: 10
            }
        }
    }

    // ---- Reusable Thick Progress Bar ----
    component ThickBar: Rectangle {
        id: bar
        property real ratio: 0
        property color fillColor: root.memColor
        height: 8
        radius: 4
        color: "#2a2b38"

        Rectangle {
            width: Math.max(height, Math.min(1, Math.max(0, bar.ratio)) * parent.width)
            visible: bar.ratio > 0.005
            height: parent.height
            radius: 4
            color: bar.fillColor
            Behavior on width { NumberAnimation { duration: 350 } }
        }
    }

    // ---- Reusable Hero Card (CPU / GPU) ----
    component HeroCard: Rectangle {
        id: card
        property string title: ""
        property string subtitle: ""
        property color dotColor: root.cpuColor
        property real pct: 0
        property var temp: null
        property string extraText: ""
        property string memLabel: ""
        property string memFigure: ""
        property real memRatio: 0
        property color memBarColor: root.memColor

        radius: 12
        color: root.bgTile
        border.width: 1
        border.color: "#18ffffff"
        implicitHeight: heroCol.implicitHeight + 24

        ColumnLayout {
            id: heroCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Rectangle {
                    implicitWidth: 7; implicitHeight: 7; radius: 3.5
                    color: card.dotColor
                }
                Controls.Label {
                    text: card.title
                    color: root.textMain
                    font.pixelSize: 13
                    font.weight: Font.Bold
                }
                Controls.Label {
                    Layout.fillWidth: true
                    text: card.subtitle
                    elide: Text.ElideRight
                    color: root.textFaint
                    font.pixelSize: 11
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                RingGauge {
                    value: card.pct
                    arcColor: card.dotColor
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Controls.Label {
                        text: "TEMP"
                        color: root.textFaint
                        font.pixelSize: 9
                        font.letterSpacing: 1
                    }
                    Controls.Label {
                        text: card.temp !== null && card.temp !== undefined ? (card.temp + "°C") : "—"
                        color: (card.temp >= 85) ? root.dangerColor : (card.temp >= 70) ? root.warnColor : root.textMain
                        font.pixelSize: 20
                        font.weight: Font.Bold
                    }
                    Controls.Label {
                        text: card.extraText
                        color: root.textDim
                        font.pixelSize: 11
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Label {
                        text: card.memLabel
                        color: root.textDim
                        font.pixelSize: 11
                    }
                    Item { Layout.fillWidth: true }
                    Controls.Label {
                        text: card.memFigure
                        color: root.textMain
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                    }
                }
                ThickBar {
                    Layout.fillWidth: true
                    ratio: card.memRatio
                    fillColor: card.memBarColor
                }
            }
        }
    }

    // ---- Full Representation (Desktop Widget / Popup) ----
    fullRepresentation: Item {
        Layout.minimumWidth: 440
        Layout.preferredWidth: 510
        Layout.minimumHeight: mainCol.implicitHeight + 28
        Layout.preferredHeight: mainCol.implicitHeight + 28

        Rectangle {
            anchors.fill: parent
            radius: 16
            color: root.bgCard
            border.width: 1
            border.color: root.borderCard

            ColumnLayout {
                id: mainCol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                spacing: 10

                // Header
                RowLayout {
                    Layout.fillWidth: true
                    Controls.Label {
                        text: "SYSTEM & LOCAL LLM"
                        color: root.textDim
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.2
                    }
                    Item { Layout.fillWidth: true }
                    Controls.Label {
                        text: root.connected ? root.uptime : "sin conexión :8090"
                        color: root.connected ? root.textFaint : root.dangerColor
                        font.pixelSize: 11
                    }
                }

                // CPU & GPU Heroes
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    HeroCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        title: "CPU"
                        subtitle: root.cpuName
                        dotColor: root.cpuColor
                        pct: root.cpuPct
                        temp: root.cpuTemp
                        extraText: "load " + root.load1m.toFixed(2)
                        memLabel: "RAM"
                        memFigure: root.ramUsed.toFixed(1) + " / " + root.ramTotal.toFixed(0) + " GB"
                        memRatio: root.ramTotal > 0 ? (root.ramUsed / root.ramTotal) : 0
                        memBarColor: root.memColor
                    }

                    HeroCard {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        title: "GPU"
                        subtitle: root.gpuName
                        dotColor: root.gpuColor
                        pct: root.gpuPct
                        temp: root.gpuTemp
                        extraText: root.gpuPower !== null && root.gpuPower !== undefined ? (root.gpuPower + " W") : ""
                        memLabel: "VRAM"
                        memFigure: root.vramUsedGb.toFixed(1) + " / " + root.vramTotalGb.toFixed(0) + " GB"
                        memRatio: root.vramTotalGb > 0 ? (root.vramUsedGb / root.vramTotalGb) : 0
                        memBarColor: root.memColor
                    }
                }

                // Disk Bar
                Rectangle {
                    Layout.fillWidth: true
                    radius: 10
                    color: root.bgTile
                    border.width: 1
                    border.color: "#18ffffff"
                    implicitHeight: 36

                    RowLayout {
                        anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                        spacing: 10
                        Controls.Label {
                            text: "Disk"
                            color: root.textDim
                            font.pixelSize: 11
                        }
                        ThickBar {
                            Layout.fillWidth: true
                            ratio: root.diskPct / 100.0
                            fillColor: root.diskColor
                        }
                        Controls.Label {
                            text: root.diskUsedGb + " / " + root.diskTotalGb + " GB" + (root.diskTemp !== null && root.diskTemp !== undefined ? ("  " + root.diskTemp + "°") : "")
                            color: root.textMain
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                        }
                    }
                }

                // Last 10 min graph
                Rectangle {
                    Layout.fillWidth: true
                    radius: 12
                    color: root.bgTile
                    border.width: 1
                    border.color: "#18ffffff"
                    implicitHeight: 96

                    ColumnLayout {
                        anchors { fill: parent; margins: 10 }
                        spacing: 4

                        RowLayout {
                            Layout.fillWidth: true
                            Controls.Label {
                                text: "Last 10 min"
                                color: root.textDim
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                            Item { Layout.fillWidth: true }
                            Row {
                                spacing: 10
                                Row {
                                    spacing: 4
                                    Rectangle { width: 10; height: 4; radius: 2; color: root.cpuColor; anchors.verticalCenter: parent.verticalCenter }
                                    Controls.Label { text: "CPU"; color: root.textFaint; font.pixelSize: 10 }
                                }
                                Row {
                                    spacing: 4
                                    Rectangle { width: 10; height: 4; radius: 2; color: root.gpuColor; anchors.verticalCenter: parent.verticalCenter }
                                    Controls.Label { text: "GPU"; color: root.textFaint; font.pixelSize: 10 }
                                }
                            }
                        }

                        Canvas {
                            id: historyCanvas
                            Layout.fillWidth: true
                            Layout.fillHeight: true

                            Connections {
                                target: root
                                function onCpuHistoryChanged() { historyCanvas.requestPaint(); }
                                function onGpuHistoryChanged() { historyCanvas.requestPaint(); }
                            }

                            onPaint: {
                                var ctx = getContext("2d");
                                ctx.reset();
                                var w = width;
                                var h = height;
                                if (w <= 4 || h <= 4) return;

                                function drawSeries(arr, strokeCol, fillTop, fillBot) {
                                    if (!arr || arr.length < 2) return;
                                    var maxPts = 120;
                                    var n = arr.length;
                                    var stepX = w / Math.max(1, maxPts - 1);
                                    var startX = w - (n - 1) * stepX;

                                    var pts = [];
                                    for (var i = 0; i < n; i++) {
                                        var v = Math.max(0, Math.min(100, Number(arr[i] || 0)));
                                        pts.push({
                                            x: startX + i * stepX,
                                            y: h - 3 - (v / 100.0) * (h - 6)
                                        });
                                    }

                                    // Smooth curve
                                    ctx.beginPath();
                                    ctx.moveTo(pts[0].x, pts[0].y);
                                    for (var j = 1; j < pts.length - 1; j++) {
                                        var mx = (pts[j].x + pts[j + 1].x) / 2;
                                        var my = (pts[j].y + pts[j + 1].y) / 2;
                                        ctx.quadraticCurveTo(pts[j].x, pts[j].y, mx, my);
                                    }
                                    ctx.lineTo(pts[pts.length - 1].x, pts[pts.length - 1].y);

                                    ctx.lineWidth = 1.8;
                                    ctx.strokeStyle = strokeCol;
                                    ctx.stroke();

                                    // Gradient fill
                                    ctx.lineTo(pts[pts.length - 1].x, h);
                                    ctx.lineTo(pts[0].x, h);
                                    ctx.closePath();
                                    var grad = ctx.createLinearGradient(0, 0, 0, h);
                                    grad.addColorStop(0, fillTop);
                                    grad.addColorStop(1, fillBot);
                                    ctx.fillStyle = grad;
                                    ctx.fill();
                                }

                                drawSeries(root.cpuHistory, "#b996ff", "rgba(185,150,255,0.22)", "rgba(185,150,255,0.0)");
                                drawSeries(root.gpuHistory, "#5fc48a", "rgba(95,196,138,0.20)", "rgba(95,196,138,0.0)");
                            }
                        }
                    }
                }

                // Local Models Header
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 2
                    Controls.Label {
                        text: "LOCAL MODELS · llama-swap :8086"
                        color: root.textDim
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.1
                    }
                    Item { Layout.fillWidth: true }
                    Controls.Label {
                        visible: root.statusToast !== ""
                        text: root.statusToast
                        color: root.warnColor
                        font.pixelSize: 11
                    }
                }

                // Model Cards
                Repeater {
                    model: root.modelsList
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        radius: 11
                        color: root.bgTile
                        border.width: 1
                        border.color: modelData.active ? "#445fc48a" : "#18ffffff"
                        implicitHeight: mCol.implicitHeight + 16

                        ColumnLayout {
                            id: mCol
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 9 }
                            spacing: 6

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 7
                                Rectangle {
                                    implicitWidth: 8; implicitHeight: 8; radius: 4
                                    color: !modelData.active ? root.textFaint
                                         : (modelData.health === "ready" ? root.gpuColor : root.warnColor)
                                }
                                Controls.Label {
                                    text: modelData.name || modelData.id
                                    color: root.textMain
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                }
                                Controls.Label {
                                    text: ":" + modelData.port
                                    color: root.blueColor
                                    font.pixelSize: 11
                                }
                                Item { Layout.fillWidth: true }
                                Controls.Label {
                                    text: {
                                        if (!modelData.active) return modelData.enabled ? "Bajo demanda · precarga" : "Bajo demanda";
                                        var base = modelData.health === "ready" ? "Listo" : "Cargando…";
                                        if (modelData.process && modelData.process.rss_gb !== undefined) {
                                            base += " · RAM " + modelData.process.rss_gb + "G";
                                        }
                                        return base;
                                    }
                                    color: modelData.active ? (modelData.health === "ready" ? root.gpuColor : root.warnColor) : root.textFaint
                                    font.pixelSize: 11
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6

                                Controls.Label {
                                    Layout.fillWidth: true
                                    text: modelData.mode || ""
                                    color: root.textFaint
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                }

                                // Activate / Stop
                                Rectangle {
                                    visible: !modelData.active
                                    implicitWidth: actLbl.implicitWidth + 18
                                    implicitHeight: 24
                                    radius: 6
                                    color: actMouse.containsMouse ? "#1f5438" : "#143825"
                                    opacity: root.actionBusy ? 0.5 : 1.0
                                    Controls.Label {
                                        id: actLbl
                                        anchors.centerIn: parent
                                        text: "▶ Cargar"
                                        color: root.gpuColor
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                    }
                                    MouseArea {
                                        id: actMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.modelAction(modelData.id, "start")
                                    }
                                }

                                Rectangle {
                                    visible: modelData.active
                                    implicitWidth: stopLbl.implicitWidth + 18
                                    implicitHeight: 24
                                    radius: 6
                                    color: stopMouse.containsMouse ? "#522024" : "#3a1618"
                                    opacity: root.actionBusy ? 0.5 : 1.0
                                    Controls.Label {
                                        id: stopLbl
                                        anchors.centerIn: parent
                                        text: "■ Descargar"
                                        color: root.dangerColor
                                        font.pixelSize: 11
                                        font.weight: Font.DemiBold
                                    }
                                    MouseArea {
                                        id: stopMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.modelAction(modelData.id, "stop")
                                    }
                                }

                                Rectangle {
                                    visible: modelData.active
                                    implicitWidth: rstLbl.implicitWidth + 16
                                    implicitHeight: 24
                                    radius: 6
                                    color: rstMouse.containsMouse ? "#21446b" : "#17324f"
                                    opacity: root.actionBusy ? 0.5 : 1.0
                                    Controls.Label {
                                        id: rstLbl
                                        anchors.centerIn: parent
                                        text: "⟳"
                                        color: root.blueColor
                                        font.pixelSize: 12
                                        font.weight: Font.Bold
                                    }
                                    MouseArea {
                                        id: rstMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.modelAction(modelData.id, "restart")
                                    }
                                }

                                // Autostart toggle
                                Rectangle {
                                    implicitWidth: autoLbl.implicitWidth + 14
                                    implicitHeight: 24
                                    radius: 6
                                    color: autoMouse.containsMouse ? "#2c2e3d" : "#222330"
                                    border.width: 1
                                    border.color: modelData.enabled ? "#44ffd76a" : "#18ffffff"
                                    opacity: root.actionBusy ? 0.5 : 1.0
                                    Controls.Label {
                                        id: autoLbl
                                        anchors.centerIn: parent
                                        text: modelData.enabled ? "★ Precarga" : "☆ Precarga"
                                        color: modelData.enabled ? root.warnColor : root.textFaint
                                        font.pixelSize: 10
                                    }
                                    MouseArea {
                                        id: autoMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: root.modelAction(modelData.id, modelData.enabled ? "disable" : "enable")
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
