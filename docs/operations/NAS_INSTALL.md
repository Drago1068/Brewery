# Install on a UGREEN NAS (UGOS Pro)

When this is done, the app runs on your NAS and you open it at
`http://<NAS address>:18101` from your computer or your phone. The Tilt app can
send readings to it too.

It answers on your home network only. Do not forward port 18101 on your router:
that address is plain HTTP. To let people outside your home in, use
[a web address for reviewers](#a-web-address-for-reviewers).

Time needed: about 30 minutes, most of it waiting for the first build.

## Step 1. Install Docker (in the NAS web page)

1. Open the NAS web page in your browser and log in with your NAS account.
2. Open **App Center**, search for **Docker** and click **Install**.
3. When it says it is installed, click **Done**. This also creates a shared
   folder named **docker**.

## Step 2. Find the NAS address

Look at the browser's address bar while you are on the NAS web page. The
numbers before the colon are the NAS address. For example, in
`http://192.168.1.50:9999` the address is `192.168.1.50`.

So that this address never changes, reserve it for the NAS in your router's
settings (often called "DHCP reservation" or "static lease"). If it changes,
your bookmarks and Tilt link stop working.

The rest of this guide uses `192.168.1.50`. Use your own address instead.

## Step 3. Turn on SSH (in the NAS web page)

1. Open **Control Panel** and click **Terminal**.
2. Tick **Enable** for SSH, keep port **22**, and click **Apply**. Leave the
   automatic shut-off off until you finish, because the first build takes a
   while.

## Step 4. Connect from your computer

On Windows, open the Start menu, type **PowerShell** and open it. Then type,
using your NAS user name and address:

```powershell
ssh yourNASusername@192.168.1.50
```

Type `yes` if it asks whether to continue, then your NAS password. Nothing shows
on screen while you type the password; that is normal. Then become the
administrator:

```sh
sudo -i
```

Type your NAS password again. Every command below is pasted into this same
window. In PowerShell, right-click pastes.

## Step 5. Download the app

```sh
cd /volume1/docker
docker run --rm -v /volume1/docker:/git alpine/git clone https://github.com/Drago1068/Brewery.git /git/brewery
cd /volume1/docker/brewery
```

If the first line says "No such file or directory", run `ls /` and look for a
folder named `volume2` or similar. Use the one that has a `docker` folder in it,
in this command and in every command below.

## Step 6. Set up and start

```sh
sh infrastructure/docker/nas-setup.sh
```

It asks three things:

1. **NAS address.** It shows the address it found. Press Enter if it matches
   step 2, or type the right one.
2. **The password you will log in with.** At least 12 characters. Nothing shows
   while you type.
3. **Gemini API key.** This turns on the AI features. Press Enter to
   skip it for now (see "Add the AI key later" below).

It then writes all the settings to a file named `.env` (with random passwords
for the database) and builds the app. The first build takes 5 to 15 minutes.
When it prints `Done`, open `http://192.168.1.50:18101` and log in with user
name `brewer` and the password you chose.

You can now turn SSH off again: **Control Panel > Terminal**, untick
**Enable**, click **Apply**. Turn it back on whenever a step below needs it.

## Step 7. Import your BeerSmith recipes

1. In BeerSmith, make a backup with **File > Backup**, and unzip it on your
   computer.
2. In the NAS web page, open **File Manager**, then **docker > brewery >
   import**, and upload the unzipped files (at least `Recipe.bsmx`; include
   `Style.bsmx` too).
3. Connect with SSH (steps 3 and 4), then run:

```sh
cd /volume1/docker/brewery
docker compose exec api python -m brewing_api.import_beersmith /import --user brewer --dry-run
docker compose exec api python -m brewing_api.import_beersmith /import --user brewer
```

The first import command only reports what it would import. The second one
saves it. The `import` folder is never uploaded to GitHub.

Importing again later is safe. Recipes that did not change are skipped, and a
recipe you changed in BeerSmith gets a new version.

## Step 8. Connect the Tilt

1. On your phone, open `http://192.168.1.50:18101`, open the batch and tap
   **Connect a Tilt**, then **Copy link**.
2. In the Tilt app, open **Logging**, turn on **Cloud URL**, and paste the link.

Your phone must be on your home Wi-Fi with the Tilt app running for readings to
arrive. Readings sent while it is away from home are lost.

## Add the AI key later

The key turns on the recipe review, batch diagnosis and recipe ideas. It is a
Google Gemini key; a Gemini app subscription does not include it.

1. Sign in at aistudio.google.com/apikey and click **Create API key**, then copy
   the key.
2. Optional: on the same page click **Set up billing** next to the project. The
   free tier works without it, but Google may then read and use what the app
   sends to improve its products. With billing on it does not.

Then connect with SSH and run, replacing `your-key` with your key. The last line
asks one tiny question and says whether the key works:

```sh
cd /volume1/docker/brewery
sed -i '/^GEMINI_API_KEY=/d' .env
echo 'GEMINI_API_KEY=your-key' >> .env
docker compose up -d --wait
docker compose exec api python -m brewing_api.check_ai
```

To check how well the batch diagnosis finds causes, this gives the AI 13 made-up
batches with a known fault and marks its answers. It takes several minutes and
does not touch your recipes or batches:

```sh
docker compose exec api python -m brewing_api.check_diagnosis
```

## Add another brewery or person

In the app, open **Settings** and scroll to **Breweries and people**.

- **+ New brewery** makes an empty brewery with its own recipes, inventory,
  batches, equipment, name and logo. Leave **I use this brewery too** checked if
  you want to open it yourself. Once you have two, the brewery name at the top
  of the app becomes a menu for changing between them.
- **+ New person** makes a sign-in for someone else. They see only the breweries
  you check for them.
- **Can sign off skills** lets that person confirm in the Academy, under
  **Practical skills**, that someone else has shown a skill. It works together
  with **Review only**. The Admin can always sign off; nobody can sign off
  their own skills.

Only the Admin (the first sign-in, made when the app was installed) sees this
section and can change a brewery's name or logo. Everyone else can change only
their own profile and password.

The sign-in name can be changed in **Settings > Profile**. The import command in
step 7 still uses `--user brewer` for your first brewery after that. For another
brewery, use its name, for example `--user "Production brewery"`.

If someone forgets their password, use **New password** next to their name. If
you forget your own, connect with SSH and run:

```sh
cd /volume1/docker/brewery
docker compose exec api python -m brewing_api.reset_password
```

It lists the sign-in names, then asks which one and for the new password.

## Update to a new version

```sh
cd /volume1/docker/brewery
sh infrastructure/docker/backup.sh
docker run --rm -v /volume1/docker/brewery:/git -w /git alpine/git pull
docker compose up -d --build
```

Database changes run by themselves when the app starts.

## Backups

```sh
cd /volume1/docker/brewery
sh infrastructure/docker/backup.sh
```

This saves two files named with today's date and time in
**docker > brewery-backups**: the database (`.dump`) and uploaded photos
(`-media.tar`).

To back up every night at 3 AM, run this once:

```sh
(crontab -l 2>/dev/null; echo "0 3 * * * cd /volume1/docker/brewery && sh infrastructure/docker/backup.sh") | crontab -
```

Copy the `brewery-backups` folder off the NAS from time to time, for example
to a USB drive.

To restore a backup (this replaces everything currently in the app), use the
two file names from the backup:

```sh
cd /volume1/docker/brewery
sh infrastructure/docker/restore.sh ../brewery-backups/brewing-20261216-030000.dump ../brewery-backups/brewing-20261216-030000-media.tar
```

It asks you to type `RESTORE` before it changes anything.

## A web address for reviewers

This gives the app an encrypted web address (`https://...ts.net`) that works
anywhere, through Tailscale's free Personal plan. Nothing changes on your router,
and your home address keeps working. Anyone can open the sign-in page, so give
every person their own sign-in with a strong password.

1. Connect to the NAS with SSH as in Step 3, then run:

   ```sh
   cd /volume1/docker/brewery
   sh infrastructure/docker/remote-access.sh on
   ```

2. Open the link it prints and sign in to Tailscale (a Google, Microsoft or
   Apple account works), then click **Connect**.
3. It prints a second link the first time. Open it and turn on **Funnel**.
4. It prints your web address. The first time, wait up to 10 minutes for it.
5. Open <https://login.tailscale.com/admin/machines>, click the **...** button
   beside **brewery** and choose **Disable key expiry**. Otherwise the web
   address stops working after about six months.
6. In the app, open **Settings > Breweries and people > + New person**. Check
   the brewery they may see and **Review only**. They can look at everything in
   that brewery and comment, but not change anything.

Reviewers press **Comment** at the top of any screen. You read and tick off the
comments under **Settings > Comments > All comments**.

After 10 wrong passwords for a name within 10 minutes, the web address refuses
that name until the 10 minutes have passed. Signing in at home still works.

To turn the web address off again:

```sh
cd /volume1/docker/brewery
sh infrastructure/docker/remote-access.sh off
```

## Stop or start the app

```sh
cd /volume1/docker/brewery
docker compose down          # stops it; your data is kept
docker compose up -d         # starts it again
```

The app starts by itself after the NAS restarts. Never run
`docker compose down -v`: it deletes the database.

## If something goes wrong

- **"Cross-site request" error when saving:** you opened the app at a different
  address from the one setup used. Use `http://<NAS address>:18101` exactly. If
  the NAS address changed (say to `192.168.1.60`), connect with SSH and run:

  ```sh
  cd /volume1/docker/brewery
  sed -i 's|^PUBLIC_ORIGIN=.*|PUBLIC_ORIGIN=http://192.168.1.60:18101|; s|^CORS_ORIGINS=.*|CORS_ORIGINS=http://192.168.1.60:18101|' .env
  docker compose up -d
  ```

- **Page does not load:** run `docker compose ps` in the brewery folder. All
  three lines (db, api, web) should say `healthy`. If not, send me the output
  of `docker compose logs --tail 50 api web`.
