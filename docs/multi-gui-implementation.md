# GTasks — Implementação completa da arquitetura multi-GUI para GNOME e KDE Plasma

## 1. Objetivo
Implementar uma arquitetura multi-interface no GTasks (https://github.com/rafatosta/gtasks), com interfaces nativas GNOME e KDE Plasma e um único núcleo compartilhado. O projeto é uma prova de conceito para futura aplicação no DriveSync. Criar a branch feature/multi-gui a partir da main atual. Executar toda a implementação, não apenas planejamento ou protótipo.

## 2. Requisitos fundamentais
- Um aplicativo, nome, ícone, identificador e entrada no menu.
- Preservar GTK/Libadwaita existente; implementar Qt 6/Qt Quick/Kirigami com paridade funcional.
- Core compartilhado como biblioteca interna, sem daemon ou processo independente.
- GTK no Flatpak principal; KDE como extensão opcional.
- Seleção automática por desktop e seleção manual nas preferências quando ambas disponíveis.
- Compartilhar dados, contas, configurações e histórico.
- Preservar GNOME Builder, Meson e Flatpak; não introduzir regressões.

## 3. Auditoria inicial
Inspecionar integralmente módulos, dependências, regras acopladas à GUI, modelos, serviços, persistência, preferências, estados, traduções, recursos, GTK/Adwaita, manifestos Flatpak, Meson, GNOME Builder, testes e GitHub Actions. Executar testes existentes e estabelecer baseline funcional e de desempenho. Usar diagnóstico para implementar, sem parar no planejamento.

## 4. Arquitetura
Estrutura conceitual: Core (models, services, repositories, persistence, preferences, presentation), Launcher, GUI (GTK e Qt), Data, Packaging (Flatpak principal e extensão KDE), Tests, Documentation. Adaptar à organização real sem reorganizações indiscriminadas.

### 4.1 Core
Módulos Python compartilhados, independentes de GTK, Adwaita, Qt e Kirigami: modelos, regras, listas e tarefas, operações locais/remotas, persistência, preferências, serviços, validações, erros, estados e apresentação semântica. Preservar GLib/Gio e outras dependências não gráficas adequadas. Não reimplementar funcionalidades desnecessariamente.

### 4.2 Execução
Cada GUI importa e executa o Core no próprio processo. Ao fechar, encerrar todo o aplicativo. Troca de interface por reinicialização controlada. Não introduzir daemon, serviço de fundo, nova API D-Bus GUI–Core, REST, sockets ou sistema próprio de plugins. Preservar D-Bus já usado pelos serviços.

### 4.3 Apresentação
Centralizar textos, mensagens, estados semânticos, ações, validações, erros, formatação, identificadores semânticos de ícones e informações de listas/tarefas quando adequado. Cada GUI renderiza com componentes nativos; não criar abstração universal de widgets.

### 4.4 Concorrência
Auditar GLib Main Loop, event loop Qt, callbacks, operações assíncronas, threads, temporizadores e atualizações de estado. Criar adaptadores específicos quando necessário, mantendo regras compartilhadas. Rede e persistência não devem bloquear indevidamente a thread gráfica.

## 5. GUI GNOME
Migrar GTK/Libadwaita existente para o Core, preservando layout, navegação, componentes, aparência, responsividade, atalhos, preferências, diálogos, funcionalidades, acessibilidade e integrações. Não redesenhar. Única alteração visual prevista: seletor de interface nas preferências.

## 6. GUI KDE
Implementar Qt 6, Qt Quick e Kirigami completos, com convenções KDE. Avaliar PySide6 e compatibilidade com QML, runtime GNOME, extensão Flatpak e Builder; justificar alternativa se necessária. Usar GTK como referência estrutural e funcional, preservando páginas, hierarquia, fluxos, textos, ações, navegação, adaptação e atalhos, sem exigir equivalência pixel a pixel.
Equivalentes indicativos: AdwApplicationWindow → Kirigami.ApplicationWindow; AdwNavigationSplitView → PageRow/navegação apropriada; AdwPreferencesPage → preferências KDE; AdwActionRow → listas/formulários; AdwAlertDialog → diálogo Qt/Kirigami; AdwToast → notificações transitórias; GtkListView → ListView; GtkEntry → TextField; GtkTextView → TextArea. Validar APIs reais.
Paridade integral: listas locais e Google Tasks, múltiplas contas, CRUD de listas/tarefas, subtarefas, datas, notas, conclusão/reabertura, movimentação, atualização manual/automática, preferências, correção ortográfica nativa, traduções, atalhos, confirmações, carregamento, erros, navegação adaptativa e seletor de GUI. Auditar outras funcionalidades existentes e portar todas.

## 7. Autenticação fora do escopo
Preservar GOA, autenticação, serviços Google Tasks, regras de contas e comportamento quando serviços do hospedeiro indisponíveis. Não criar OAuth próprio, provedores novos ou integração de contas KDE. Ausência de GOA não deve impedir tarefas locais.

## 8. Launcher
Ponto de entrada independente de toolkit. Consultar preferência antes de importar GUI; detectar XDG_CURRENT_DESKTOP (valores compostos, capitalização, ausência); descobrir interfaces e compatibilidade; executar somente a selecionada; preservar argumentos e códigos de saída.
Modo automático padrão: GNOME → GTK; Plasma → Qt se extensão disponível/compatível, senão GTK; demais/desconhecidos → GTK. Seleção manual tem prioridade e permite Qt no GNOME/outros e GTK no Plasma.
Fallback GTK quando interface selecionada indisponível, incompatível ou falha comprovada na inicialização. Evitar loops, preservar dados, registrar motivo e informar usuário; não mascarar falhas durante uso normal. Não sobrescrever preferência manual por indisponibilidade temporária.

## 9. Preferências
Adicionar Aparência → Interface gráfica nas duas GUIs, respeitando organização existente. Opções Automática (padrão), GNOME (GTK/Libadwaita), KDE Plasma (Qt/Kirigami). Texto: “Escolha a interface gráfica utilizada pelo aplicativo. No modo automático, a interface acompanha o ambiente desktop.”
Mostrar seletor somente quando ambas instaladas e compatíveis; ocultar quando apenas GTK. Persistir valores estáveis auto, gtk, qt em configuração compartilhada acessível sem toolkit, preferencialmente mecanismo existente.
Troca efetiva: solicitar confirmação, verificar operações pendentes e alterações não salvas, persistir após confirmação, encerrar GUI com segurança, reiniciar via launcher. Diálogo “Reiniciar aplicativo?” / “A alteração da interface gráfica será aplicada após reiniciar o GTasks. Suas tarefas e configurações serão preservadas.” Ações Cancelar/Reiniciar. Não reiniciar se GUI efetiva não mudar. Garantir ausência de duas GUIs simultâneas. Mesmos textos e comportamento nas duas interfaces.

## 10. Flatpak
Manter io.github.rafatosta.gtasks e runtime GNOME atual salvo necessidade comprovada. Pacote principal: Core, launcher, GTK, recursos, traduções e dependências padrão; não incluir Qt/Kirigami de produção.
Extensão sugerida io.github.rafatosta.gtasks.UI.Kde (validar nomenclatura Flatpak/Flathub): GUI Qt, bibliotecas, QML, plugins, bindings Python e recursos específicos. Usar Core do principal, sem duplicar regras/dados; sem entrada própria no menu.
Implementar Extension Points oficiais: declaração, montagem, identificação, descoberta, caminhos de bibliotecas/QML, compatibilidade de versões, validação e fallback. Configurar ambiente Qt apenas ao executá-lo; não interferir no GTK.
Investigar download-if e on-xdg-desktop-{desktop_name}, metadados e compatibilidade Flatpak/Flathub/clientes. Desejado: GNOME/outros recebem GTK; Plasma recebe GTK + extensão KDE automaticamente quando suportado. Permitir instalação manual oficial da extensão em qualquer desktop compatível. Não criar gerenciador próprio nem permissões excessivas para controlar Flatpak hospedeiro. Se instalação condicional inviável, manter extensão opcional e documentar.
Validar instalação, atualização, remoção, versões, disponibilidade após reinício, remoção com Qt selecionado e restauração. Considerar necessidade de encerrar sandbox completo para mudança de extensões.

## 11. GNOME Builder
Preservar abertura, Meson, build Flatpak, Run, depuração, logs, testes e manifestos atuais. GTK deve continuar funcionando sem ajustes manuais.
Criar configurações/manifestos/scripts para compilar, executar e depurar Qt no mesmo projeto, disponibilizar dependências, construir extensão, testar QML, seleção automática/manual e fallback. Avaliar manifesto de desenvolvimento com ambas GUIs, separado da distribuição de produção por Extension Points.
Não exigir Plasma no hospedeiro; permitir execução explícita e simulação de desktop para desenvolvimento/testes. Não substituir Builder por Qt Creator ou outro IDE obrigatório.

## 12. Persistência e identidade
Compartilhar ID, nome, ícone, banco, diretórios, preferências, listas, tarefas, histórico, contas, traduções e recursos. Preservar caminhos e formatos existentes; sem migrações destrutivas ou bancos separados. Preservar instância única se existente, independentemente de toolkit. Uma entrada no menu.

## 13. Internacionalização e acessibilidade
Preservar idiomas e reutilizar catálogos, evitar duplicação de textos. Traduzir novas preferências e diálogos; datas regionais, teclado, ordem de foco, identificação acessível, temas claro/escuro, escalas e janelas compactas. Respeitar convenções nativas.

## 14. Testes
Executar testes existentes antes/depois e adicionar:
- Core: independência de toolkits, regras, persistência, preferências, validações, erros, operações assíncronas e dados compartilhados.
- GUIs: paridade, navegação, CRUD, subtarefas, datas, notas, preferências, correção ortográfica, falhas, traduções, acessibilidade.
- Launcher: GNOME/Plasma, desktop composto/desconhecido/ausente, extensão presente/ausente/incompatível, falha inicial, argumentos, automático/manual, prioridade manual e fallback.
- Troca: GTK→Qt, Qt→GTK, automático/manual nos dois sentidos, cancelamento, alterações não salvas, operações pendentes, persistência, reinício, remoção/restauração de extensão, preservação de dados, ausência de duplicação de processos.
- Flatpak: instalação principal/extensão/condicional quando suportada, atualização, remoção, QML, dependências, dados, fallback, sandbox e ambas GUIs.
- Builder: abertura, compilação, execução e depuração de ambas GUIs, testes, build principal/extensão.
- Desempenho: RSS/PSS, inicialização, tamanho instalado principal/extensão, dependências carregadas, memória após troca, encerramento completo. Confirmar ausência de carregamento simultâneo GTK/Qt e daemon/processo residual. Comparar baseline.

## 15. GitHub Actions
Atualizar automações para testes Core, GTK, Qt, launcher, troca, builds principal/extensão, validação de manifestos e artefatos de teste instaláveis via repositório Flatpak local ou mecanismo oficial. Preservar automações não afetadas. Não publicar releases, criar tags ou realizar merge automático na main.

## 16. Documentação
Documentar arquitetura, responsabilidades, módulos, Core sem daemon, contrato GUI–Core, launcher, seleção automática/manual, preferências, troca, Extension Points, instalação/remoção, Builder, compilação/execução KDE, Flatpak, testes, desempenho e limitações.
Criar documento específico sobre reutilização no DriveSync: launcher, detecção, descoberta, Extension Points, Qt/Kirigami sobre runtime GNOME, dependências, versões, fallback, internacionalização, Builder e testes de distribuição. Distinguir GTasks (biblioteca interna, chamadas diretas, sem daemon, seleção automática/manual) de DriveSync (Engine independente, D-Bus, execução contínua, seleção exclusivamente automática). Não modificar DriveSync.

## 17. Execução incremental
Auditoria/baseline → desacoplar Core → migrar GTK → regressões → launcher → preferências → Extension Points → Qt completo → troca → Builder → empacotamento → Actions → paridade → distribuição → desempenho → auditoria final → documentação. Commits por responsabilidade. Prosseguir autonomamente até concluir todas as etapas tecnicamente viáveis; resolver dependências, compilação e integração. Não deixar placeholders, simulações ou TODOs impeditivos. Não alterar fora do escopo sem justificativa.

## 18. Critérios de conclusão
Core independente sem daemon; GTK funcional e visualmente preservado; Qt com paridade; launcher automático; seleção manual nas duas GUIs; troca segura; identidade e dados únicos; extensão KDE; fallback; Builder operacional; testes disponíveis aprovados; manifestos/CI/documentação atualizados; sem regressões conhecidas introduzidas.

## 19. Relatório final e validação local
Relatar alterações, decisões, arquivos, dependências adicionadas/removidas, testes, desempenho, memória, tamanhos Flatpak/extensão, comandos de build/execução, procedimentos Builder e instalação da extensão, limitações, riscos, commits e conclusões para DriveSync.
Na nuvem, executar tudo que o ambiente permitir. Se faltar display, Builder, Flatpak, GOA ou infraestrutura gráfica, não simular sucesso: registrar comandos, erros e roteiro reproduzível de validação local no Fedora. Distinguir implementado, efetivamente testado e pendente de validação externa. Entregar implementação funcional completa, não apenas proposta.
