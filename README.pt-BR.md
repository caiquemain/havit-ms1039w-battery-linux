# Monitor de Bateria Havit MS1039W para Linux

[Read in English](README.md)

Indicador leve e sem dependências externas para a bandeja do sistema (System Tray) e CLI no Linux para o mouse sem fio **Havit MS1039W** (e outros mouses compatíveis baseados no protocolo Telink `248A:5B2F` / `248A:5B2E`).

## Recursos

- **Ícone nativo na bandeja do sistema** via `org.kde.StatusNotifierItem` (`Gio` D-Bus) — funciona direto no Ubuntu GNOME (`ubuntu-appindicators`), KDE Plasma, XFCE e Waybar/Hyprland sem instalar pacotes `pip` ou `apt` extras.
- **Visual limpo focado na porcentagem**: ícone minimalista do mouse colorido conforme o nível (7 estados, incluindo carregando `⚡`) + porcentagem em texto ao lado, sem ícone redundante de bateria.
- **Tempo estimado de carregamento (ETA)**: estima o tempo restante usando a curva da bateria de 500 mAh e calibra automaticamente pela taxa real medida durante a recarga.
- **Inteligente com modo de repouso**: mantém a última porcentagem lida enquanto o mouse dorme em vez de piscar `0%`.
- **Notificações nativas** (`notify-send`):
  - Aviso em **20%** e alerta crítico em **10%** (sem ficar repetindo notificações até você recarregar).
  - Aviso discreto ao conectar para carregar.
- **Idioma automático** (Português e Inglês conforme o idioma do sistema).
- **CLI com saída JSON** (`havit-battery --json`) pronta para Waybar e Polybar.

## Requisitos

- Linux com Python 3.9+ e `python3-gi` (já vem instalado no Ubuntu, Fedora e na maioria das distros).
- `notify-send` (`libnotify-bin`) para notificações.
- Suporte a StatusNotifierItem na barra (ativo por padrão no Ubuntu GNOME, KDE Plasma, etc.).

## Instalação

```bash
git clone https://github.com/caiquemain/havit-ms1039w-battery-linux.git
cd havit-ms1039w-battery-linux
./install.sh --udev
```

O que o `install.sh` faz:
1. Instala o app e gera os ícones SVG em `~/.local/share/havit-ms1039w-battery/`.
2. Cria o comando CLI em `~/.local/bin/havit-battery`.
3. Configura o início automático em `~/.config/autostart/havit-ms1039w-battery.desktop`.
4. Com `--udev`, instala `udev/99-havit-ms1039w.rules` para liberar leitura sem `sudo` tanto no receptor 2.4GHz (`248a:5b2f`) quanto no modo cabeado USB-C (`248a:5b2e`).
5. Inicia o indicador imediatamente em segundo plano.

Para instalar a regra `udev` manualmente:

```bash
sudo cp udev/99-havit-ms1039w.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

*(Desconecte e reconecte o receptor/cabo USB-C uma vez após aplicar a regra udev.)*

## Uso via CLI

```bash
havit-battery          # Saída simples (ex.: 84% [2.4GHz])
havit-battery --json   # Saída JSON para Waybar / Polybar / scripts
havit-battery --debug  # Diagnóstico completo com pacote HID bruto
```

### Exemplo de módulo no Waybar

```json
"custom/mouse-battery": {
    "exec": "~/.local/bin/havit-battery --json",
    "return-type": "json",
    "interval": 30,
    "format": "󰍽 {}"
}
```

## Desinstalação

```bash
./uninstall.sh
```

## Notas sobre Hardware e Protocolo

O **Havit MS1039W** utiliza chipset Telink expondo:
- **Receptor 2.4GHz:** `248a:5b2f`
- **Modo cabeado USB-C:** `248a:5b2e`

A leitura usa ioctls nativos de `hidraw` no Linux (`HIDIOCSFEATURE` / `HIDIOCGFEATURE`) na interface HID vendor-defined (`Usage Page 0xFF00`, Feature Report ID `0x0C`, 33 bytes):
1. Envio do handshake: `0C 01 F0 00 <seq> 01 01 FF ...`
2. Consulta de bateria: `0C 01 20 00 <seq> 00 00 ...`
3. Leitura do Feature Report `0x0C`: o byte `0x12` (índice `18`) retorna a porcentagem (`1–100`) e o byte `0x13` (índice `19`) indica o estado de carregamento.

Outros mouses sem fio baseados no mesmo protocolo Telink `248A:5B2F` / `248A:5B2E` (como algumas revisões do Inphic IN9 e Delux M800 Pro) também podem funcionar diretamente.

## Licença

[MIT](LICENSE)
