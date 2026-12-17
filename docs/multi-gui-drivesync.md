# Reutilização no DriveSync

O launcher do GTasks resolve a preferência antes dos imports gráficos. A descoberta usa metadados de uma extensão Flatpak com API versionada e verifica os arquivos montados. O processo Qt recebe caminhos privados de módulos Python, bibliotecas, plugins e QML. Uma falha de inicialização permite abrir GTK com o ambiente original. Depois de a janela ficar pronta, uma falha de execução preserva o status do processo.

No DriveSync, reutilize a detecção de desktop, a descoberta, o isolamento das dependências e os testes de instalação e remoção. A escolha deve ser exclusivamente automática. O Engine já tem ciclo de vida independente e se comunica por D-Bus. Fechar ou trocar o frontend deve manter a sincronização do Engine. No GTasks, o controlador vive dentro do frontend e encerra junto com ele.

Mantenha os textos em um catálogo por idioma e os componentes visuais em cada toolkit. Ao atualizar os SDKs, valide os plugins Qt, o loader QML, o ABI dos bindings e as bibliotecas transitivas dentro do runtime GNOME. No Builder, teste a abertura de ambas as interfaces sem Plasma no host. Antes de adotar o modelo de distribuição, valide um repositório Flatpak com as duas refs, instalação condicional, atualização independente, remoção e fallback.
