import QtQuick
import QtQml.Models
import QtQuick.Controls as QQC

QQC.Menu {
    id: menu
    required property var editor
    property var word: ({ start: 0, end: 0, suggestions: [] })

    function openAt(position, x, y) {
        word = backend.spelling(editor.text, position)
        popup(editor, Qt.point(x, y))
    }

    Instantiator {
        model: menu.word.suggestions
        delegate: QQC.MenuItem {
            required property string modelData
            text: modelData
            onTriggered: {
                const start = menu.word.start
                menu.editor.remove(start, menu.word.end)
                menu.editor.insert(start, modelData)
            }
        }
        onObjectAdded: (index, item) => menu.insertItem(index, item)
        onObjectRemoved: (index, item) => menu.removeItem(item)
    }
    QQC.MenuItem {
        text: backend.text("Ignore Word"); visible: menu.word.end > menu.word.start
        onTriggered: backend.acceptWord(menu.editor.text.slice(menu.word.start,menu.word.end),false)
    }
    QQC.MenuItem {
        text: backend.text("Add to Dictionary"); visible: menu.word.end > menu.word.start
        onTriggered: backend.acceptWord(menu.editor.text.slice(menu.word.start,menu.word.end),true)
    }
    QQC.Menu {
        id: languages
        title: backend.text("Language")
        enabled: backend.preferences["spell-check-enabled"] && dictionaries.count > 0
        Instantiator {
            id: dictionaries
            model: backend.dictionaries()
            delegate: QQC.MenuItem {
                required property string modelData
                text: Qt.locale(modelData).nativeLanguageName + " (" + modelData + ")"
                checked: modelData === backend.spellingLanguage
                checkable: true
                onTriggered: backend.setPreference("spelling-language", modelData)
            }
            onObjectAdded: (index, item) => languages.insertItem(index, item)
            onObjectRemoved: (index, item) => languages.removeItem(item)
        }
    }
    QQC.MenuSeparator {}
    QQC.MenuItem { text: backend.text("Cut"); enabled: !!menu.editor.selectedText && !menu.editor.readOnly; onTriggered: menu.editor.cut() }
    QQC.MenuItem { text: backend.text("Copy"); enabled: !!menu.editor.selectedText; onTriggered: menu.editor.copy() }
    QQC.MenuItem { text: backend.text("Paste"); enabled: menu.editor.canPaste && !menu.editor.readOnly; onTriggered: menu.editor.paste() }
    QQC.MenuItem { text: backend.text("Select All"); enabled: menu.editor.length > 0; onTriggered: menu.editor.selectAll() }
}
