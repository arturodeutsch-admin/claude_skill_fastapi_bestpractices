# Running the API

Contents: [The user](#the-user) · [Files and permissions](#files-and-permissions) · [pm2](#pm2) · [Start with the server](#start-with-the-server) · [Check it](#check-it) · [Update](#update) · [Move from root](#move-from-root)

The API runs with **pm2, under its own restricted user without login**, never as root. If the API or one of its packages has a flaw, the attacker gets only what that user can do, not the whole server.

The examples use `loans-api` as the name of the user and `/srv/loans-api` as the folder. Do not run these commands on a server without authorization.

## The user

```bash
sudo useradd --system --user-group --create-home --home-dir /var/lib/loans-api --shell /usr/sbin/nologin loans-api
sudo chmod 750 /var/lib/loans-api
```

- One user per API, so that one cannot read the settings of another.
- No password, no SSH key, and not in the groups `sudo`, `docker` or `adm`. Belonging to `docker` is the same as being root.
- Ports below 1024 need special permission. Use a higher one, such as 8000, with the proxy in front.

## Files and permissions

The API can read its code but not change it. It writes only where it needs to:

```bash
sudo chown -R root:loans-api /srv/loans-api
sudo chmod -R u=rwX,g=rX,o= /srv/loans-api
sudo chmod 640 /srv/loans-api/.env
sudo install -d -o loans-api -g loans-api -m 750 /var/log/loans-api
```

- Give it also any other folder where it writes, such as reports.
- Create the virtual environment inside the project, with a Python that every user can run. One in `/root` or in a personal folder does not work.
- Install Node and pm2 for the whole system. With `nvm` they stay in the folder of one person, and the restricted user cannot open them.

## pm2

`ecosystem.config.js`, in the folder of the project:

```javascript
module.exports = {
  apps: [
    {
      name: "loans-api",
      cwd: "/srv/loans-api",
      script: "/srv/loans-api/.venv/bin/uvicorn",
      args: "main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1",
      interpreter: "none",
      exec_mode: "fork",
      instances: 1,
      kill_timeout: 30000,
      max_restarts: 10,
      min_uptime: "10s",
      exp_backoff_restart_delay: 200,
      merge_logs: true,
      out_file: "/var/log/loans-api/out.log",
      error_file: "/var/log/loans-api/error.log",
    },
  ],
};
```

- `interpreter: "none"`, because uvicorn is not a Node script. The `cluster` mode of pm2 is only for Node: keep `fork` with one instance. For more processes use `--workers` of uvicorn, after checking that nothing, such as a log file rotated by the API, breaks with several.
- If the proxy is on another server, use the internal address in `--host`, the address of the proxy in `--forwarded-allow-ips`, and a firewall that only lets the proxy in.
- `kill_timeout` gives the current requests time to finish.
- No passwords in this file: they are in `.env`. pm2 saves the variables it was started with in its own folder.
- Rotate the log files, for example with `logrotate` and its `copytruncate` option.

Start it as the restricted user. `sudo -u` works although the user has no login:

```bash
cd /srv/loans-api
sudo -u loans-api -H pm2 start ecosystem.config.js
sudo -u loans-api -H pm2 save
```

Always write `sudo -u loans-api -H`. **`sudo pm2 ...` without a user opens another pm2 that belongs to root**, and the API would run as root. The `uid` option of pm2 is not enough either: pm2 itself would still be root.

## Start with the server

```bash
sudo pm2 startup systemd -u loans-api --hp /var/lib/loans-api
```

This creates the service `pm2-loans-api`, which starts pm2 as that user with the processes of the last `pm2 save`. It is the only command here that runs pm2 as root.

## Check it

```bash
ps -eo user:20,args | grep -E "uvicorn|PM2" | grep -v grep
sudo -u loans-api test -w /srv/loans-api/main.py && echo "WRONG: it can change its own code"
sudo -u loans-api sudo -n true 2>/dev/null && echo "WRONG: it can use sudo"
```

The first one must show `loans-api` in uvicorn and in pm2, and never `root`. Restart the server once, in a quiet moment, and check that the API comes back.

## Update

1. Install the code and the packages with the user that owns them, not with the restricted one. Give the new files the same permissions.
2. Run the tests.
3. `sudo -u loans-api -H pm2 restart loans-api`, and check the health route. With several servers, do one at a time, unless the version needs all of them together.

## Move from root

The API stops for a few seconds, so choose a quiet moment and have the way back ready.

1. Create the user and the permissions. Check that it can read the project and write its logs and reports: old files may belong to root.
2. Delete the API from the pm2 of root and save it: `sudo pm2 delete loans-api && sudo pm2 save`. Otherwise both compete for the port after a restart of the server.
3. Start it as the restricted user, run the commands of [Check it](#check-it) and test a real request.
4. Way back: delete it from the new pm2 and start it again in the old one.
5. Change the passwords and keys in `.env` if anyone who should not know them could read that file.
