# Login com Google pelo navegador

O GTasks usa o navegador padrão para autorização e o chaveiro da sessão para guardar o token de renovação. O aplicativo fala diretamente com o Google Tasks nas duas interfaces. A autenticação do GNOME continua disponível pelas Contas Online do sistema.

## Preparar o cliente OAuth

1. No projeto Google Cloud do GTasks, habilite **Google Tasks API** e configure a tela de consentimento.
2. Adicione os escopos `openid`, `email` e `https://www.googleapis.com/auth/tasks`. Os escopos de identidade permitem identificar a conta autorizada e associá-la à conta existente do GNOME quando ambas usam o mesmo e-mail.
3. Crie um cliente **Aplicativo para computador** e baixe o JSON. No modo Teste, inclua as contas autorizadas na lista de testadores. Para uso público, siga a verificação do escopo sensível.
4. Para testar no checkout, execute `GTASKS_GOOGLE_OAUTH_CONFIG=/caminho/cliente.json python3 -m gtasks.main`. Para usar o Flatpak, copie o JSON para `~/.var/app/io.github.rafatosta.gtasks/config/gtasks/google-oauth.json` e abra o GTasks.
5. Para compilar uma distribuição com um cliente oficial, forneça o arquivo de cliente Desktop em `gtasks/auth/google-oauth.json` durante a construção. A instalação Meson já inclui esse diretório. O cliente Desktop é público por design. O arquivo não deve conter tokens de usuário nem credenciais de clientes Web.

## Validar no GNOME e KDE Plasma

- Abra **Preferências → Contas Google → Entrar com Google**. Confirme que o navegador volta por um endereço IPv4 de loopback, que as listas aparecem e que são possíveis leitura, criação e edição de tarefas.
- Feche e abra novamente. Verifique a renovação sem novo consentimento, a partir do chaveiro do sistema. No Plasma, o back-end do KWallet ou outro provedor precisa expor a interface Secret Service. O Flatpak solicita acesso a `org.freedesktop.secrets`.
- Conecte a mesma conta pelas Contas Online do GNOME e pelo navegador. Confira que aparece uma vez. Com os dois métodos conectados, o GTasks usa a credencial do navegador. Ao removê-la, pode voltar à conta do GNOME usando a mesma identificação local.
- Para desconectar pelo GTasks, confirme **Desconectar conta Google**. Essa ação remove a credencial do chaveiro neste dispositivo. Gerencie concessões do Google na página de conexões da Conta Google.
- Repita com o chaveiro ausente ou bloqueado e com o consentimento negado. Confira que o GTasks exibe o erro e continua abrindo as tarefas locais.

O configurador usa OAuth Desktop com PKCE S256, verificação de estado e callback temporário restrito a `127.0.0.1`. O banco SQLite guarda somente a identidade e o vínculo entre provedores. Os tokens de acesso ficam em memória, e os tokens de renovação ficam no Secret Service.
