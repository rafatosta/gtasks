import QtQuick
import QtQuick.Controls as QQC
import org.kde.kirigami as Kirigami

QQC.TextField {
    id: field
    selectByMouse: true
    Accessible.name: placeholderText
    property var marks: []
    function updateMarks() {
        marks = field.visible && backend.preferences["spell-check-enabled"]
            ? backend.spellingRanges(text) : []
    }
    Timer { id: debounce; interval: 160; onTriggered: field.updateMarks() }
    onTextChanged: debounce.restart()
    onVisibleChanged: debounce.restart()
    Connections {
        target: backend
        function onPreferencesChanged() { debounce.restart() }
    }

    // TextField has no QTextDocument. Use its own glyph positions for each mark,
    // including bidirectional runs and the horizontal scroll of a long entry.
    Item {
        anchors.fill: parent
        anchors.leftMargin: field.leftPadding
        anchors.rightMargin: field.rightPadding
        clip: true
        Repeater {
            model: field.marks
            delegate: Rectangle {
                required property var modelData
                readonly property rect startRect: {
                    void field.cursorRectangle
                    return field.positionToRectangle(modelData.start)
                }
                readonly property rect endRect: {
                    void field.cursorRectangle
                    return field.positionToRectangle(modelData.end)
                }
                x: Math.min(startRect.x, endRect.x) - field.leftPadding
                width: Math.abs(endRect.x - startRect.x)
                height: 1
                // positionToRectangle leaves out the vertical padding; the cursor has it.
                y: field.cursorRectangle.y + field.cursorRectangle.height - 1
                color: Kirigami.Theme.negativeTextColor
            }
        }
    }
    SpellingMenu { id: menu; editor: field }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onClicked: mouse => menu.openAt(field.positionAt(mouse.x), mouse.x, mouse.y)
    }
    Keys.onMenuPressed: event => {
        menu.openAt(cursorPosition, cursorRectangle.x, cursorRectangle.y + cursorRectangle.height)
        event.accepted = true
    }
}
