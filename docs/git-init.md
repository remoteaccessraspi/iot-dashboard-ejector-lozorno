# git init

Nový projekt na tomto Raspberry Pi, účet GitHub `remoteaccessraspi`, vetva `main`.

`NAZOV` v príkazoch nahraď názvom repozitára, napríklad `novy-projekt`. Príkazy patria do nového adresára, nie do `iot-dashboard-ejector-lozorno`.

## Kľúč

Na tomto Pi sa kľúč nikam nezadává. Git použije `/home/pi/.ssh/id_ed25519`. Účet `remoteaccessraspi` ho už pozná. Stránka **New repository** pole na kľúč nemá. `git remote` ani `git push` o kľúč nežiadajú.

Kľúč sa vloží len na počítači, ktorý GitHub ešte nepozná. Kam: účet `remoteaccessraspi` → **Settings** → **SSH and GPG keys** → **New SSH key**. Do poľa Key patrí verejný riadok. Súkromný súbor bez `.pub` sa nikam nevkladá.

Verejný kľúč tohto Pi (`/home/pi/.ssh/id_ed25519.pub`):

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPDLoq82RWCe5tCACU+IzeohZFP+gwIPmKxqPf42l9j3 ejector-lozorno
```

Title: `ejector-lozorno`. Key type: Authentication Key.

## 1. Prázdny repozitár

1. Prihlásiť sa na [github.com](https://github.com) ako `remoteaccessraspi`.
2. **New repository**, názov `NAZOV`.
3. README, `.gitignore` ani licenciu nepridávať.

## 2. Overenie

```bash
ssh -T git@github.com
```

Očakávaná odpoveď: `Hi remoteaccessraspi! You've successfully authenticated, but GitHub does not provide shell access.`

## 3. git init

```bash
cd /home/pi/NAZOV
git init -b main
git config user.name "Miroslav Florek"
git config user.email "remote.access.raspi@gmail.com"
```

Autor sa zapíše do `.git/config` nového projektu. Globálny `~/.gitconfig` na Pi nie je.

## 4. Prvý commit a push

Do commitu nepatria heslá, `secrets.yaml`, kľúč OpenAI, súbory databázy ani `/home/pi/.ssh/id_ed25519`.

```bash
git add .
git commit -m "Prvy commit."
git remote add origin git@github.com:remoteaccessraspi/NAZOV.git
git push -u origin main
```

## 5. Kontrola

```bash
git status -sb
git remote -v
```

`git status` ukáže `## main...origin/main`. `git remote -v` ukáže `git@github.com:remoteaccessraspi/NAZOV.git`.

Ďalší commit z toho istého adresára:

```bash
git push origin main
```
