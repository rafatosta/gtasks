# GTasks multi-GUI no Fedora

## Implementação

A base é a revisão 09d2bc78 da main. O ponto de entrada consulta a chave GSettings `interface` e reconhece GNOME, KDE e Plasma nos componentes de XDG_CURRENT_DESKTOP. A preferência explícita tem prioridade. A extensão monta em /app/extensions/kde. Seu ramo 1 identifica a primeira versão do contrato. O pacote principal mantém o runtime GNOME 51, as permissões, a entrada no menu e o ID io.github.rafatosta.gtasks. O manifesto da extensão usa o SDK KDE e bindings PySide6 Essentials e shiboken6 selecionados pela versão exata de patch Qt 6.10 do SDK com hashes fixos para x86_64 e aarch64.

O GTK chama diretamente o núcleo. Para Qt, o launcher aguarda o processo gráfico e recebe a confirmação de inicialização por um pipe privado. Esse processo executa o controlador e os repositórios. O pai permanece sem toolkit, preserva o ambiente de fallback e termina ao fechar a aplicação. A identidade Gio.Application encaminha a ativação. O banco permanece em XDG_DATA_HOME/gtasks/tasks.db. O cliente Google e a descoberta GOA são compartilhados. Os controladores usam um executor serial para trabalho local e um executor para operações remotas. GTK entrega callbacks pelo GLib e Qt os entrega por sinais enfileirados.

## Construção e instalação local

Em um perfil de teste com Flathub configurado, execute na raiz do checkout:

```sh
app=io.github.rafatosta.gtasks
ext=$app.UI.Kde
flatpak install --user flathub org.gnome.Platform//51 org.gnome.Sdk//51 org.kde.Sdk//6.10
flatpak-builder --user --install --force-clean --repo=repo build-main "$app.json"
flatpak-builder --user --install --force-clean --repo=repo build-kde "packaging/kde/$ext.json"
flatpak build-update-repo repo
flatpak run "$app"
flatpak run --env=XDG_CURRENT_DESKTOP=KDE "$app"
flatpak info --user --show-size "$app"
flatpak info --user --show-size "$ext//1"
```

Abra o checkout no GNOME Builder, escolha o manifesto principal da raiz e use **Build**, **Run** e o painel de testes. Verifique GTK com a extensão ausente. Para testar o pacote com a extensão instalada, encerre todas as instâncias antes de usar o segundo comando de execução acima. Na configuração de execução do Builder, simule Plasma com XDG_CURRENT_DESKTOP=KDE e confira se a extensão está montada no sandbox utilizado pelo Builder. Após instalar a extensão, escolha o manifesto packaging/builder/io.github.rafatosta.gtasks.json no Builder. Ele também declara a extensão durante o build e usa KDE como desktop de teste. Para depuração Qt, acompanhe o processo filho gtasks.qt_worker. No desenvolvimento nativo, com PySide6, Kirigami, Enchant, PyGObject e o schema instalado, use:

```sh
GTASKS_DEVELOPMENT=1 XDG_CURRENT_DESKTOP=KDE python3 -m gtasks.main
GTASKS_TEST_GTK=1 GTASKS_TEST_QT=1 GTASKS_TEST_SWITCH=1 python3 -m unittest discover -s tests -v
```

## Evidências e limites

No Debian, a suíte original passou nos 66 testes com Xvfb e o dicionário português. Após disponibilizar o dicionário pt_BR para o Enchant, os 74 testes passaram, inclusive a classe de ortografia GTK. O teste Qt carregou a janela Kirigami com o backend offscreen e encerrou o event loop. Outro teste criou lista, tarefa e subtarefa via Qt, editou data e notas, marcou conclusão e confirmou no SQLite a persistência e a exclusão da árvore. Uma execução separada com Xvfb mediu 0,532 s até o primeiro callback após a criação da janela, RSS 99.484 KiB e PSS 97.155 KiB para o processo gráfico Qt. O mapeamento incluía Qt6 e estava livre de libgtk-4. A medição exclui o launcher. Em uma segunda execução pelo launcher, uma nova invocação saiu com código zero e ativou a instância existente. O launcher usou RSS/PSS de 25.280/20.192 KiB e o processo Qt usou 135.584/130.136 KiB. Ao enviar SIGTERM ao launcher, o processo gráfico também encerrou. Ambas as medições usaram uma instalação nativa. Essa primeira amostra Qt usou o estilo Fusion. A tabela abaixo usa os controles KDE e o tema Breeze.

A distribuição trouxe libadwaita 1.7, insuficiente para Adw.ShortcutsDialog. Com GTK 4.20.1 e libadwaita 1.8.0 isolados no ambiente de teste, a janela GTK completa abriu nas duas revisões e todos os 74 testes passaram novamente.

| Frontend nativo | Tempo mediano em três aberturas | RSS mediana | PSS mediana |
| --- | ---: | ---: | ---: |
| GTK original em 09d2bc7 | 0,678 s | 143.568 KiB | 131.502 KiB |
| GTK multi-GUI | 0,635 s | 143.724 KiB | 131.678 KiB |
| Kirigami com controles KDE | 0,880 s | 149.220 KiB | 146.897 KiB |

O ponto de medição é o primeiro retorno ao loop de eventos após a ativação, sob Xvfb. Para reproduzir no checkout de interesse, execute `python3 tools/measure-frontend.py gtk` ou `python3 tools/measure-frontend.py qt` com o schema compilado e sem instância existente. Para a revisão anterior, use o mesmo script pelo caminho absoluto a partir daquele checkout. Os processos GTK mapearam somente GTK entre os dois toolkits, e o processo Qt mapeou somente Qt.

Bubblewrap falhou no Cloud com “setting up uid map: Read-only file system”. O GitHub Actions construiu e instalou as duas refs x86_64 da revisão f84c943. O Flatpak informou 1.259.520 bytes para o aplicativo e 268.037.120 bytes para a extensão, sem contar runtimes compartilhados. Essa execução identificou uma colisão com o nome de arquivo manifest.json reservado pelo Builder. O contrato próprio passou a usar frontend-api.json. Uma segunda execução identificou incompatibilidade entre os símbolos privados do Qt 6.10.3 do SDK e os bindings 6.10.0. A revisão 10291f1 usou bindings 6.10.3, abriu o QML no runtime GNOME e passou pelas provas de remoção, restauração e atualização.

O teste de troca em uma sessão D-Bus isolada confirmou GTK → Qt → GTK pelo launcher real. Verificou a confirmação GTK, o veto a rascunho no Qt, a preservação de uma tarefa no banco, o PID do launcher após a troca e o encerramento do processo Qt. A suíte com esse cenário totalizou 75 testes.

O [CI da revisão a03b9a2](https://github.com/rafatosta/gtasks/actions/runs/50254425664) aprovou os três jobs, incluindo abertura do QML instalado, remoção, restauração, atualização e instalação condicional em repositórios de usuário vazios com XDG_CURRENT_DESKTOP igual a GNOME ou KDE. O tamanho instalado final em x86_64 foi de 729.088 bytes para o principal e 271.481.344 bytes para a extensão, além do runtime compartilhado. As capturas das duas interfaces e as instruções de troca estão no [README principal](../README.md).

## Roteiro de aceitação

1. No Fedora, abra uma lista local existente. Crie e edite tarefas com data, notas e subtarefas. Reabra, conclua, mova e exclua itens nas duas interfaces. Teste uma segunda conta GOA e o cache offline. Compare os dados após cada troca.
2. Em Aparência, cancele e confirme a troca. Repita com editor aberto e sincronização em andamento. Verifique a janela compacta, teclado, leitor de tela, ortografia, temas e idiomas nas duas interfaces.
3. Com Qt selecionado, encerre o aplicativo, execute `flatpak uninstall --user "$ext//1"` e reabra. Confira o aviso no GTK e a preferência preservada. Reinstale a extensão a partir do repositório local e repita a seleção. Teste instalação limpa em Plasma e GNOME pelo mesmo remoto para validar download-if.
4. Execute uma segunda instância durante cada sessão, confirme a ativação da primeira janela, alterne interfaces e inspecione RSS/PSS em /proc/PID/smaps_rollup para o launcher e a GUI. Verifique /proc/PID/maps e a ausência dos processos após encerrar.
5. Valide os dois builds e a depuração no Builder. Registre versões dos SDKs, arquitetura, tamanhos instalados, tempos de três inicializações por GUI e logs de QML. A paridade visual, o fluxo de edição, o calendário e os recursos de ortografia exigem revisão funcional adicional.
