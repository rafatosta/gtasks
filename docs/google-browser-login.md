# Login com Google pelo navegador

O GTasks usa o navegador padrão para autorização e o chaveiro da sessão para guardar o token de renovação. O aplicativo fala diretamente com o Google Tasks nas duas interfaces. A autenticação do GNOME continua disponível pelas Contas Online do sistema.

## Preparar o cliente OAuth

1. No projeto Google Cloud do GTasks, habilite **Google Tasks API** e configure a tela de consentimento.
2. Adicione os escopos `openid`, `email` e `https://www.googleapis.com/auth/tasks`. Os escopos de identidade permitem identificar a conta autorizada e associá-la à conta existente do GNOME quando ambas usam o mesmo e-mail.
3. Crie um cliente **Aplicativo para computador** e baixe o JSON. No modo Teste, inclua as contas autorizadas na lista de testadores. Para uso público, siga a verificação do escopo sensível.
4. Para testar no checkout, execute `GTASKS_GOOGLE_OAUTH_CONFIG=/caminho/cliente.json python3 -m gtasks.main`. Para usar o Flatpak, copie o JSON para `~/.var/app/io.github.rafatosta.gtasks/config/gtasks/google-oauth.json` e abra o GTasks.
5. Para builds da `main` no GitHub Actions, cadastre o conteúdo completo do JSON em **Settings → Secrets and variables → Actions → New repository secret**, com o nome `GTASKS_GOOGLE_OAUTH_JSON`. O workflow valida o JSON, inclui somente o ID e o segredo do cliente Desktop, e verifica a configuração dentro do Flatpak. Pull requests e builds sem a variável geram o pacote sem login pelo navegador.

## Build local do Flatpak

```sh
python3 tools/configure-google-oauth.py --input /caminho/cliente-desktop.json
flatpak-builder --user --force-clean --install build-main io.github.rafatosta.gtasks.json
```

O mesmo arquivo é usado pelo build via Meson e pelo manifesto de desenvolvimento do Builder. A configuração gerada é ignorada pelo Git. Use `python3 tools/configure-google-oauth.py --clear` antes de montar um pacote sem OAuth. O cliente Desktop acompanha o pacote e pode ser extraído dele. Forneça somente um cliente do tipo Desktop, preparado para distribuição, e mantenha os tokens de usuário no chaveiro.

## Validar no GNOME e KDE Plasma

- Abra **Preferências → Contas Google → Entrar com Google**. Confirme que o navegador volta por um endereço IPv4 de loopback, que as listas aparecem e que são possíveis leitura, criação e edição de tarefas.
- Feche e abra novamente. Verifique a renovação sem novo consentimento, a partir do chaveiro do sistema. No Plasma, o back-end do KWallet ou outro provedor precisa expor a interface Secret Service. O Flatpak solicita acesso a `org.freedesktop.secrets`.
- Conecte a mesma conta pelas Contas Online do GNOME e pelo navegador. Confira que aparece uma vez. Com os dois métodos conectados, o GTasks usa a credencial do navegador. Ao removê-la, pode voltar à conta do GNOME usando a mesma identificação local.
- Para desconectar pelo GTasks, confirme **Desconectar conta Google**. Essa ação remove a credencial do chaveiro neste dispositivo. Gerencie concessões do Google na página de conexões da Conta Google.
- Repita com o chaveiro ausente ou bloqueado e com o consentimento negado. Confira que o GTasks exibe o erro e continua abrindo as tarefas locais.

O configurador usa OAuth Desktop com PKCE S256, verificação de estado e callback temporário restrito a `127.0.0.1`. O banco SQLite guarda somente a identidade e o vínculo entre provedores. Os tokens de acesso ficam em memória, e os tokens de renovação ficam no Secret Service.
