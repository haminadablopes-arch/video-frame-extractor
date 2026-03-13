# Extrator de Frames de Vídeo

Este projeto adiciona uma opção ao menu de contexto do Windows (clique com botão direito) para extrair todos os frames de um vídeo selecionado.

## Instalação

### 1. Pré-requisitos
- Certifique-se de ter o **Python** instalado.
    - Se não tiver, baixe em [python.org](https://www.python.org/downloads/).
    - **Importante**: Durante a instalação, marque a caixa **"Add Python to PATH"**.

### 2. Instalar Dependências
Abra o terminal nesta pasta e execute:
```bash
pip install -r requirements.txt
```

### 3. Registrar no Menu de Contexto
- Dê um clique duplo no arquivo `install_context_menu.bat`.
- Uma janela preta aparecerá confirmando a instalação.

## Como Usar
1. Vá até qualquer arquivo de vídeo no seu computador.
2. Clique com o **botão direito** no arquivo.
3. Selecione a opção **"Extrair Frames"**.
4. Uma janela se abrirá mostrando o progresso da extração.
5. Uma pasta com o nome `[nome_do_video]_frames` será criada no mesmo local do vídeo.

## Desinstalar
Para remover a opção do menu, basta executar o arquivo `uninstall_context_menu.bat`.
