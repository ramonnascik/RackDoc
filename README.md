# RackDoc

Sistema web para documentação e gerenciamento de infraestrutura de Datacenter, permitindo controle de sites, salas, racks, equipamentos físicos, máquinas virtuais, conexões, inventário de hardware, IPAM e topologia visual.

## Principais funcionalidades

- Gestão de Sites e Salas
- Inventário de Racks
- Cadastro de Equipamentos
- Cadastro de Máquinas Virtuais
- Gestão de Conexões físicas e lógicas
- Topologia visual da infraestrutura
- Controle de fabricantes e modelos
- Importação de modelos YAML compatíveis com NetBox
- IPAM (gestão de redes, VLANs e endereços IP)
- Controle de usuários e permissões
- Auditoria de alterações
- Monitoramento ICMP/Ping
- Exportação e importação em YAML em todas as abas e YAML geral em Configurações
- Geração de QR Code para conexões públicas
- Etiquetas de cabo com QR Code local (SVG, PNG 300 DPI, impressão e Brother P-touch `.lbx`)

---

## Arquitetura

| Componente | Tecnologia |
|---|---|
| Frontend | React 19 + Vite, servido por Nginx |
| Backend | Python 3.12 + FastAPI |
| Banco de Dados | PostgreSQL 16 |
| ORM | SQLAlchemy 2 |
| Migrações | Alembic |
| Containers | Docker Engine + Docker Compose |
| Autenticação | Argon2 + Cookies HttpOnly + CSRF |

A aplicação é executada em containers. O servidor host precisa do Debian, Docker Engine e Docker Compose Plugin; as demais dependências da aplicação são instaladas durante a construção das imagens.

```text
Navegador
   │ HTTP/HTTPS
   ▼
Frontend (Nginx - porta 8080 no host)
   │
   ▼
Backend (FastAPI - rede interna)
   │
   ▼
PostgreSQL 16 (volume persistente - rede interna)
```

---

## Requisitos do servidor

### Sistema operacional

- Debian 12 (Bookworm) ou Debian 13 (Trixie), instalação Server 64 bits.
- Arquiteturas suportadas pelo Docker incluem amd64 e arm64, entre outras. Recomenda-se amd64 para servidores convencionais.
- Acesso administrativo (`root` ou usuário com `sudo`).
- Acesso à internet para instalar pacotes e baixar as imagens necessárias.

### Recursos de hardware

| Ambiente | CPU | Memória RAM | Armazenamento |
|---|---:|---:|---:|
| Pequeno | 2 vCPU | 4 GB | 40 GB SSD |
| Médio | 4 vCPU | 8 GB | 100 GB SSD |
| Grande | 8 vCPU | 16 GB | SSD conforme crescimento do banco de dados |

Os valores são referências. Dimensione CPU, memória e armazenamento conforme quantidade de equipamentos cadastrados, frequência de monitoramento, usuários e retenção dos dados. Recomenda-se reservar espaço adicional para backups.

### Requisitos de software

- Docker Engine
- Docker Compose Plugin (`docker compose`)
- Git
- `curl` e `ca-certificates`

Não é necessário instalar Python, Node.js, PostgreSQL ou Nginx diretamente no Debian: esses componentes são executados nos containers.

---

# Instalação no Debian 12 ou Debian 13

Os comandos abaixo devem ser executados no terminal do servidor com um usuário que tenha permissão `sudo`.

## 1. Atualizar o Debian e instalar ferramentas básicas

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y ca-certificates curl git
```

## 2. Instalar Docker Engine e Docker Compose Plugin

Configure o repositório oficial do Docker:

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Adicione o repositório correspondente à versão instalada do Debian (Bookworm para Debian 12 ou Trixie para Debian 13):

```bash
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
```

Instale o Docker Engine, Buildx e o plugin do Compose:

```bash
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Habilite e inicie o serviço:

```bash
sudo systemctl enable --now docker
```

Valide a instalação:

```bash
sudo docker run hello-world
docker compose version
```

> Os comandos de instalação seguem o repositório oficial do Docker para Debian. Consulte a documentação oficial caso precise instalar uma versão específica.

## 3. Baixar o RackDoc

```bash
git clone https://github.com/ramonnascik/RackDoc.git
cd RackDoc
```

Se o projeto já estiver no servidor, entre na pasta que contém o arquivo `docker-compose.yml`.

## 4. Configurar as variáveis de ambiente

Crie o arquivo de configuração:

```bash
cp .env.example .env
nano .env
```

Gere valores fortes e exclusivos para a senha do banco, senha do administrador e chave secreta. Para gerar uma chave aleatória:

```bash
openssl rand -hex 32
```

Exemplo de configuração:

```env
APP_NAME=RackDoc
ENVIRONMENT=production
SECRET_KEY=COLOQUE_AQUI_UMA_CHAVE_ALEATORIA_FORTE
ACCESS_TOKEN_MINUTES=480
COOKIE_SECURE=false
DATABASE_URL=postgresql+psycopg://rackdoc:SENHA_FORTE_DO_BANCO@db:5432/rackdoc
POSTGRES_DB=rackdoc
POSTGRES_USER=rackdoc
POSTGRES_PASSWORD=SENHA_FORTE_DO_BANCO
BOOTSTRAP_ADMIN_USERNAME=admin
BOOTSTRAP_ADMIN_PASSWORD=SENHA_FORTE_DO_ADMIN
BOOTSTRAP_ADMIN_EMAIL=admin@rackdoc.local
CORS_ORIGINS=http://IP_DO_SERVIDOR:8080
```

**Atenção:**

- Use a mesma senha em `POSTGRES_PASSWORD` e na senha informada dentro de `DATABASE_URL`. Se a senha tiver caracteres especiais, faça o escape/URL encoding deles na URL de conexão.
- Substitua `IP_DO_SERVIDOR` pelo endereço ou domínio utilizado para acessar o RackDoc. Em caso de acesso por domínio, informe a origem completa, incluindo `https://` quando aplicável.
- `COOKIE_SECURE=false` é adequado somente para o primeiro acesso por HTTP em rede confiável. Quando o acesso HTTPS estiver configurado, altere para `COOKIE_SECURE=true` e recrie o container da API.
- A conta definida em `BOOTSTRAP_ADMIN_*` é usada para provisionar o administrador inicial. Guarde as credenciais em local seguro e altere a senha após o primeiro acesso.
- Não compartilhe nem versione o arquivo `.env`.

## 5. Construir e iniciar o RackDoc

Na pasta do projeto, execute:

```bash
sudo docker compose up --build -d
```

O Compose irá construir as imagens do frontend e backend, iniciar o PostgreSQL e executar automaticamente as migrações do banco antes de iniciar a API.

Verifique os serviços:

```bash
sudo docker compose ps
```

Acompanhe os logs:

```bash
sudo docker compose logs -f
```

Logs somente da API:

```bash
sudo docker compose logs -f api
```

## 6. Acessar o sistema

O frontend é publicado na porta **8080** do servidor:

```text
http://IP_DO_SERVIDOR:8080
```

Documentação da API:

```text
http://IP_DO_SERVIDOR:8080/docs
```

O PostgreSQL e a API não possuem portas publicadas diretamente no host. O banco permanece na rede interna do Docker.

---

## Firewall e rede

Libere somente as portas necessárias ao ambiente:

| Porta | Protocolo | Finalidade |
|---|---|---|
| 22 | TCP | SSH (administração) |
| 8080 | TCP | Acesso HTTP ao RackDoc |
| 80 | TCP | HTTP, se utilizado para redirecionamento/validação HTTPS por proxy |
| 443 | TCP | HTTPS, se configurado |

Se utilizar UFW, lembre-se de que portas publicadas pelo Docker podem contornar regras tradicionais do UFW. Faça o controle de exposição considerando as regras de firewall do Docker e da infraestrutura de rede. Não publique a porta do PostgreSQL na internet.

Para uso em produção, recomenda-se disponibilizar o RackDoc atrás de um proxy reverso com HTTPS (por exemplo, Nginx ou outro proxy dedicado), restringir o acesso à rede administrativa/VPN e ajustar `CORS_ORIGINS` para a origem efetiva. Ao habilitar HTTPS, configure `COOKIE_SECURE=true`.

---

## Banco de dados e migrações

As migrações são aplicadas automaticamente na inicialização do container da API. Para executá-las manualmente:

```bash
sudo docker compose exec api alembic upgrade head
```

Para criar uma migração durante o desenvolvimento:

```bash
sudo docker compose exec api alembic revision --autogenerate -m "descricao"
sudo docker compose exec api alembic upgrade head
```

---

## Backup e restauração

Faça backups periódicos e armazene as cópias fora do servidor RackDoc.

Criar backup do banco:

```bash
sudo docker compose exec -T db pg_dump -U rackdoc -d rackdoc > rackdoc_backup_$(date +%F_%H-%M).sql
```

Restaurar um backup em um banco existente:

```bash
cat rackdoc_backup.sql | sudo docker compose exec -T db psql -U rackdoc -d rackdoc
```

Ajuste usuário, banco e nome do arquivo caso tenha alterado os valores do `.env`. Teste periodicamente a restauração dos backups.

---

## Atualização do RackDoc

Na pasta do projeto:

```bash
git pull
sudo docker compose up --build -d
sudo docker compose ps
```

As migrações pendentes serão aplicadas na inicialização da API. Recomenda-se realizar um backup do banco antes de atualizar.

> **Importante:** nunca utilize `docker compose down -v` durante uma atualização ou manutenção comum. A opção `-v` remove os volumes, podendo apagar permanentemente os dados do PostgreSQL.

---

## Comandos úteis

```bash
# Estado dos containers
sudo docker compose ps

# Logs em tempo real
sudo docker compose logs -f

# Reiniciar os serviços
sudo docker compose restart

# Parar os serviços sem apagar os dados
sudo docker compose down

# Iniciar novamente
sudo docker compose up -d
```

## Etiquetas de cabo (QR Code e P-touch)

Cada conexão pode gerar uma etiqueta com QR Code apontando para a página pública
`/connection/{token}`. O QR é gerado localmente no navegador (nada é enviado a
serviços externos), em preto sobre branco, legível mesmo no tema escuro.

- **Fita TZe:** 12, 18 ou 24 mm (padrão 24 mm).
- **Comprimento:** 45 mm (padrão), 50 mm, 55 mm, 65 mm ou um valor livre entre 30 e 100 mm.
- **Conteúdo:** QR à esquerda, divisória tracejada e as cinco linhas centralizadas
  (equipamento/porta de origem, `<=>`, equipamento/porta de destino). Cada linha se
  ajusta à largura disponível e só usa reticências no limite legível.
- **Saídas:** impressão no tamanho físico exato (`@page`), SVG, PNG 300 DPI e `.lbx`
  para o P-touch Editor.

Rotuladora de referência: **Brother PT-E550W** com fita TZe. Os arquivos `.lbx` são
gerados no backend (`backend/app/ptouch.py`) como ZIP com `label.xml` e `prop.xml`
no esquema `2007/lbx`, com um objeto de QR Code (o P-touch Editor desenha o código)
e o texto das cinco linhas. Se a sua rotuladora ou versão do P-touch Editor recusar
o arquivo, salve um `.lbx` de exemplo no próprio P-touch e copie os atributos de
`style:paper` (`printerID`, `printerName`, margens e `format`) para as constantes
`PRINTER_ID`, `PRINTER_NAME` e `TAPES` desse módulo.

Endpoints (autenticados):

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/api/connections/{id}/label.lbx` | `.lbx` da conexão (`width`, `length`, `origin`) |
| GET | `/api/connections/labels/ptouch-batch.zip` | Lote com CSV, modelo e um `.lbx` por conexão (`ids`, `q`, `width`, `length`, `origin`) |

O lote inclui `conexoes-ptouch.csv` (UTF-8 com BOM, para o banco de dados do
P-touch Editor), `modelo-etiqueta-*.lbx`, `etiquetas/*.lbx` e um `LEIA-ME.txt`.
A tela de lote também imprime todas as etiquetas listadas, com uma ou duas vias
por cabo.

---

## Segurança operacional

- Utilize senhas fortes e exclusivas para o banco e para o administrador.
- Mantenha Debian, Docker e imagens dos containers atualizados.
- Prefira acesso HTTPS e restrinja o sistema à rede autorizada ou VPN.
- Não exponha PostgreSQL nem a API diretamente à internet.
- Proteja o arquivo `.env` e os arquivos de backup.
- Faça backups regulares e valide a restauração.
- Restrinja o acesso SSH e utilize autenticação por chave sempre que possível.

---

## Documentação oficial

- [Docker Engine no Debian](https://docs.docker.com/engine/install/debian/)
- [Docker Compose](https://docs.docker.com/compose/)
- [Debian](https://www.debian.org/)
