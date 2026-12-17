import QtQuick
import QtQuick.Controls as QQC

QQC.ToolButton {
    display: QQC.AbstractButton.IconOnly
    Accessible.name: text
    QQC.ToolTip.text: text
    QQC.ToolTip.visible: hovered
    QQC.ToolTip.delay: 700
}
