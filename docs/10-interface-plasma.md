# Interface KDE Plasma

A interface Qt é escrita em QML com os componentes do Kirigami e do Kirigami
Addons, os mesmos usados pelo frontend Plasma do DriveSync. Ela mantém as
páginas, os fluxos, os textos e os atalhos da interface GNOME, com a aparência e
o comportamento de um aplicativo KDE. O `Backend` em
`gtasks_qt/application.py` continua sendo o único ponto de contato com o Core.

## Componentes

| Função | GNOME (libadwaita) | Plasma (Kirigami) | Arquivo |
| --- | --- | --- | --- |
| Janela | `AdwApplicationWindow` | `Kirigami.ApplicationWindow` | `Main.qml` |
| Listas | `AdwNavigationSplitView`, barra lateral | `Kirigami.GlobalDrawer` fixo em janelas largas e gaveta em janelas estreitas, com `Kirigami.ListSectionHeader` e `RoundedItemDelegate` | `ListsDrawer.qml` |
| Tarefas | `AdwActionRow` em lista | `Kirigami.ScrollablePage`, `RoundedItemDelegate` com `SubtitleContentItem` | `TasksPage.qml`, `TaskDelegate.qml` |
| Estado vazio | `AdwStatusPage` | `Kirigami.PlaceholderMessage` e `Kirigami.LoadingPlaceholder` | `TasksPage.qml` |
| Editor de tarefa | `AdwDialog` com linhas de formulário | `FormCard.FormCardDialog` com conteúdo rolável, `FormCheckDelegate`, `FormDateTimeDelegate`, `FormComboBoxDelegate` | `TaskEditorDialog.qml` |
| Nome de lista e subtarefa | `AdwAlertDialog` com campo | `FormCard.FormCardDialog` | `NameDialog.qml` |
| Mover e escolher tarefa-mãe | `AdwAlertDialog` com `AdwComboRow` | `FormCard.FormCardDialog` com `FormComboBoxDelegate` | `ChoiceDialog.qml` |
| Exclusão e reinício | `AdwAlertDialog` | `Kirigami.PromptDialog` | `DeleteDialog.qml`, `Main.qml` |
| Preferências | `AdwPreferencesDialog` | camada `FormCard.FormCardPage`, salva cada alteração na hora | `PreferencesPage.qml` |
| Sobre | `AdwAboutDialog` | camada `FormCard.AboutPage` | `AboutPage.qml` |
| Atalhos | `AdwShortcutsDialog` | `FormCard.FormCardDialog` | `ShortcutsDialog.qml` |
| Avisos | `AdwToast` | `showPassiveNotification`, com Desfazer na conclusão | `Main.qml` |

Preferências, Atalhos de teclado, Sobre e Sair ficam no rodapé da gaveta, como no
DriveSync. O menu da página (F10) repete essas ações. Em janelas estreitas, a
gaveta abre sozinha enquanto nenhuma lista estiver escolhida e fecha ao escolher
uma. Escolher uma lista também sai de Preferências e Sobre.

Na gaveta, o Tab e as setas passam pelas listas, e Enter ou Espaço abre a lista em
foco. O título "Concluídas" é uma linha do `TaskModel`, logo antes das tarefas
concluídas. O Kirigami já registra Alt+Left para voltar. Não registre o mesmo
atalho de novo, porque o Qt ignora os dois quando há ambiguidade.

Os campos de texto continuam em `SpellField.qml` e `SpellingMenu.qml`, com a
correção ortográfica do Backend. O editor só fecha quando o Core confirma o
salvamento. Em caso de erro, o texto fica no diálogo e a mensagem aparece em um
`Kirigami.InlineMessage`.

## Traduções

Os textos do GTasks continuam no catálogo `gtasks` e passam por
`backend.text()`. O Kirigami Addons traduz os próprios rótulos, como os da página
Sobre e do seletor de data, chamando `i18nd()` no QML. Aplicativos KDE em C++
registram `KLocalizedContext` para isso. Como o PySide6 não tem binding do KI18n,
`gtasks_qt/localization.py` registra um objeto de contexto com as mesmas funções
e lê os catálogos `kirigami-addons6` com gettext. A extensão Flatpak copia esses
catálogos e os do Kirigami para `share/locale`, que o launcher coloca em
`XDG_DATA_DIRS`.

Depois de alterar textos no QML, rode `tools/update-qml-translations.sh`. Mantenha
cada `backend.text()` com um literal como argumento. O xgettext não extrai textos
escolhidos dentro da chamada, como `backend.text(a ? "X" : "Y")`.

## Dependências

A extensão copia do `org.kde.Sdk` os módulos QML `org.kde.kirigami`,
`org.kde.kirigamiaddons`, `org.kde.coreaddons` e `org.kde.kitemmodels`. O Kirigami
Addons do SDK 6.10 está na versão 1.13. O CI de interface usa o Debian trixie,
com a versão 1.7, então evite APIs mais novas que essa. No Fedora, instale
`kf6-kirigami`, `kf6-kirigami-addons`, `kf6-qqc2-desktop-style` e
`python3-pyside6`.

As capturas `data/screenshots/plasma-*` vêm de `tools/capture_plasma.py`, que abre
a janela real com dados fictícios.
