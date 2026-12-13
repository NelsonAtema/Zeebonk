# Zeebonk Island Adventures

A NeoForge 1.21.1 modpack that keeps itself up to date.

## Install (Prism Launcher)

1. Install [Prism Launcher](https://prismlauncher.org/).
2. Download [Zeebonk-Island-Adventures-Prism.zip](https://github.com/NelsonAtema/Zeebonk/raw/main/Zeebonk-Island-Adventures-Prism.zip).
3. In Prism: **Add Instance** > **Import** > pick the zip > **OK**.
4. Launch it. The first start downloads all mods (about 700 MB); after that, every start checks for updates.


## If it does not start

If Prism says **"Process failed to start"** (or, in Dutch, *"Het systeem kan het opgegeven bestand niet vinden"*) right after *Running Pre-Launch command*, your instance came from an older zip. Fix it once:

1. Right-click the instance > **Edit** > **Settings** > **Custom commands**.
2. Set the pre-launch command to (no quotes):

   ```
   $INST_JAVA -jar packwiz-installer-bootstrap.jar https://raw.githubusercontent.com/NelsonAtema/Zeebonk/main/pack.toml
   ```

Use Prism Launcher 12 or newer: it keeps the Java path in one piece even when it has spaces in it.
