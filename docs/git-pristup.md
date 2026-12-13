# Prístup na existujúci GitHub a nový projekt

Tento Raspberry Pi sa na GitHub prihlasuje účtom **remoteaccessraspi** cez SSH. Nový projekt sa zakladá pod tým istým účtom. Heslo k gitu na tomto stroji nie je uložené a program `gh` tu nie je nainštalovaný.

## Čo už je nastavené

| | |
|---|---|
| GitHub účet | `remoteaccessraspi` |
| Existujúci repozitár | `git@github.com:remoteaccessraspi/iot-dashboard-ejector-lozorno.git` |
| Vetva | `main` |
| SSH kľúč | `/home/pi/.ssh/id_ed25519` |
| Komentár kľúča | `ejector-lozorno` |
| Odtlačok | `SHA256:qt00bLAtDScY2NrOuqfdjwFs4pLdBwsbcNcNyGfJCMA` |
| Autor commitov v tomto repozitári | Miroslav Florek `<remote.access.raspi@gmail.com>` |

Autor je zapísaný len v `.git/config` tohto projektu. Globálny `~/.gitconfig` na Pi nie je.

Overenie, že kľúč GitHub pustí:

```bash
ssh -T git@github.com
```

Odpoveď, ktorú tento stroj dostáva: `Hi remoteaccessraspi! You've successfully authenticated, but GitHub does not provide shell access.`

## Klon tohto projektu

```bash
git clone git@github.com:remoteaccessraspi/iot-dashboard-ejector-lozorno.git
```

Aktualizácia už naklonovaného stromu je `./git_pull.sh` (rebase z `origin/main`).

## Kedy a kam sa kľúč zadáva

Na tomto Pi sa kľúč nikam nevpisuje. Súbor `/home/pi/.ssh/id_ed25519` už na disku je a účet `remoteaccessraspi` ho už pozná. Stránka **New repository** pole na kľúč nemá. `git remote` ani `git push` o kľúč nežiadajú. Git ho vezme sám.

Kľúč sa vloží raz, a len keď GitHub daný počítač ešte nepozná. Kam: prihlásený účet `remoteaccessraspi` → ikona účtu → **Settings** → **SSH and GPG keys** → **New SSH key**. Do poľa Key patrí jedna verejná veta zo súboru s koncovkou `.pub`. Súkromný súbor bez `.pub` sa neotvára a nikam sa nevkladá.

Verejný kľúč tohto Pi, súbor `/home/pi/.ssh/id_ed25519.pub`:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPDLoq82RWCe5tCACU+IzeohZFP+gwIPmKxqPf42l9j3 ejector-lozorno
```

Title na GitHube môže byť `ejector-lozorno`. Key type ostáva Authentication Key.

Postup `git init` pre nový projekt je v `docs/git-init.md`.

## Iný počítač

Na inom počítači vznikne vlastný SSH kľúč a jeho verejná časť sa pridá do účtu `remoteaccessraspi` v **Settings → SSH and GPG keys**. Súkromný kľúč `/home/pi/.ssh/id_ed25519` ostáva na tomto Pi a do nového projektu sa nekopíruje.

```bash
ssh-keygen -t ed25519 -C "nazov-stroja"
cat ~/.ssh/id_ed25519.pub
ssh -T git@github.com
```

## Čo do gitu nepatrí

Súkromný kľúč, `config/secrets.yaml`, heslá, kľúč OpenAI a súbory databázy. V tomto projekte ich drží `.gitignore`.
