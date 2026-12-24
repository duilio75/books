# Build and run the Django app in Docker, connecting to Postgres on the host.
#
# The container shares the host network namespace (--network host), so
# "localhost" inside the container is the host: DB_HOST=localhost from .env
# reaches Postgres on 127.0.0.1:5432 without opening it to the docker bridge.
# The app binds the host's $(PORT) directly, so no -p mapping is needed.
# Linux only; on macOS/Windows use --add-host=host.docker.internal:host-gateway
# with -e DB_HOST=host.docker.internal instead.
# Everything else comes from .env, which is intentionally not baked into the image.

IMAGE := tb-backend
PORT  := 8075
# With --network host there is no port mapping, so PORT is passed straight to
# gunicorn's --bind. Override per run if it's taken: make run PORT=8081
# Named volume holding user uploads (MEDIA_ROOT=/app/media); survives rebuilds.
MEDIA_VOLUME := tb-media
# Where media snapshots are written/read on the host.
BACKUP_DIR  := backup
BACKUP_FILE := media.tgz
# Google service account key used for reCAPTCHA Enterprise (users/recaptcha.py).
# When the file exists next to this Makefile it is mounted read-only and
# GOOGLE_APPLICATION_CREDENTIALS points at it. The container runs as the
# unprivileged "app" user, so the file must be world-readable: chmod 644.
GOOGLE_KEY      ?= $(CURDIR)/google-credentials.json
GOOGLE_KEY_PATH := /run/secrets/google-credentials.json
GOOGLE_KEY_ARGS  = $(if $(wildcard $(GOOGLE_KEY)),-v $(GOOGLE_KEY):$(GOOGLE_KEY_PATH):ro -e GOOGLE_APPLICATION_CREDENTIALS=$(GOOGLE_KEY_PATH))

.PHONY: build run serve up sh logs backup-media backup-media-dated restore-media save ship load status install-ping install-error-page pull-db restore-db

build:
	docker build -t $(IMAGE) .

run:
	docker run --rm \
		--network host \
		--env-file .env \
		-v $(MEDIA_VOLUME):/app/media \
		$(GOOGLE_KEY_ARGS) \
		$(IMAGE) \
		gunicorn backend.wsgi:application --bind 0.0.0.0:$(PORT) --workers 3

# Build then run in one step
up: build run

# Open a shell in a throwaway container (handy for debugging)
sh:
	docker run --rm -it \
		--network host \
		--env-file .env \
		-v $(MEDIA_VOLUME):/app/media \
		$(GOOGLE_KEY_ARGS) \
		$(IMAGE) /bin/sh

# ---- Ship the image to the server (no registry needed) ---------------------
# The image is saved to a gzipped tarball, copied over SSH and loaded there:
#   make save                          -> $(DIST_DIR)/$(IMAGE_FILE)
#   make ship                          -> build + save + scp + docker load + make serve on the server
#   make load                          -> load a tarball on THIS machine
#   make status                        -> is the server running the image built here?
#   make pull-db                       -> download a dump of the server's database
#   make restore-db                    -> load that dump into the local database
# .env is deliberately not in the image: copy the server's own .env separately.
SSH_HOST   ?= root@46.224.39.153
REMOTE_DIR ?= /home/manager/book
DIST_DIR   := dist
IMAGE_FILE := tb-backend.tgz

save:
	mkdir -p $(DIST_DIR)
	docker save $(IMAGE):latest | gzip -1 > $(DIST_DIR)/$(IMAGE_FILE)
	@echo "Wrote $(DIST_DIR)/$(IMAGE_FILE) ($$(du -h $(DIST_DIR)/$(IMAGE_FILE) | cut -f1))"

# Always rebuilds first, so the server never gets a stale image.
ship: build save
	@test -n "$(SSH_HOST)" || { echo "Set SSH_HOST, e.g. make ship SSH_HOST=user@server"; exit 1; }
	ssh $(SSH_HOST) 'test -d $(REMOTE_DIR)' || { echo "$(REMOTE_DIR) missing on $(SSH_HOST)"; exit 1; }
	scp $(DIST_DIR)/$(IMAGE_FILE) $(SSH_HOST):$(REMOTE_DIR)/
	ssh $(SSH_HOST) 'cd $(REMOTE_DIR) && docker load < $(IMAGE_FILE)'
	@echo "Loaded $(IMAGE) on $(SSH_HOST)"
	ssh $(SSH_HOST) 'cd $(REMOTE_DIR) && make serve'
	@echo "Restarted $(IMAGE) on $(SSH_HOST)"

# Run detached in the background (for the server): replaces the previous
# container and comes back up after a reboot or crash.
serve:
	-docker rm -f $(IMAGE) 2>/dev/null
	docker run -d \
		--name $(IMAGE) \
		--restart unless-stopped \
		--network host \
		--env-file .env \
		-v $(MEDIA_VOLUME):/app/media \
		$(GOOGLE_KEY_ARGS) \
		$(IMAGE) \
		gunicorn backend.wsgi:application --bind 0.0.0.0:$(PORT) --workers 3

# Check the container on $(SSH_HOST): running state, whether its image matches
# the local build, the HTTP status on $(PORT) and the last log lines.
status:
	@test -n "$(SSH_HOST)" || { echo "Set SSH_HOST, e.g. make status SSH_HOST=user@server"; exit 1; }
	@echo "== Container on $(SSH_HOST)"
	@ssh $(SSH_HOST) 'docker ps -a --filter name=^/$(IMAGE)$$ --format "{{.Status}}  (created {{.CreatedAt}})"' | grep . || echo "No $(IMAGE) container found"
	@echo "== Image"
	@remote=$$(ssh $(SSH_HOST) 'docker inspect -f "{{.Image}}" $(IMAGE) 2>/dev/null'); \
	 local=$$(docker inspect -f "{{.Id}}" $(IMAGE):latest 2>/dev/null); \
	 echo "server: $${remote:-none}"; echo "local:  $${local:-none}"; \
	 if [ -n "$$remote" ] && [ "$$remote" = "$$local" ]; then echo "OK: server runs the local build"; \
	 else echo "MISMATCH: server is not running the local build"; fi
	@echo "== HTTP on port $(PORT)"
	@ssh $(SSH_HOST) 'curl -s -o /dev/null -w "%{http_code}\n" --max-time 5 http://localhost:$(PORT)/ || echo "no response"'
	@echo "== Last log lines"
	@ssh $(SSH_HOST) 'docker logs --tail 10 $(IMAGE) 2>&1' || true

# Install the daily ping of BOOK_SEARCH_URL on $(SSH_HOST): copies the script
# next to the server's .env (which it reads the URL from) and writes a cron.d
# entry that runs it once a day. Safe to re-run; it overwrites both files.
# Installs cron (cronie, via dnf) first when the server does not have it.
#   log on the server: $(PING_LOG)
PING_SCRIPT := ping-book-search.sh
PING_CRON   := /etc/cron.d/tb-book-search-ping
PING_LOG    := /var/log/tb-book-search-ping.log
# minute hour (server time)
PING_TIME   ?= 17 6

install-ping:
	@test -n "$(SSH_HOST)" || { echo "Set SSH_HOST, e.g. make install-ping SSH_HOST=user@server"; exit 1; }
	ssh $(SSH_HOST) 'command -v crond >/dev/null 2>&1 || { echo "cron not found: installing cronie"; command -v dnf >/dev/null 2>&1 || { echo "No dnf on this server: install cron by hand, then re-run"; exit 1; }; dnf install -y cronie; }; systemctl enable --now crond && echo "crond: $$(systemctl is-active crond)"'
	scp deploy/cron/$(PING_SCRIPT) $(SSH_HOST):$(REMOTE_DIR)/$(PING_SCRIPT)
	ssh $(SSH_HOST) 'chmod 755 $(REMOTE_DIR)/$(PING_SCRIPT) && printf "%s\n" "# Daily ping of the book search service. Installed by make install-ping." "$(PING_TIME) * * * root $(REMOTE_DIR)/$(PING_SCRIPT) >> $(PING_LOG) 2>&1" > $(PING_CRON) && chmod 644 $(PING_CRON) && cat $(PING_CRON)'
	@echo "Installed $(PING_CRON) on $(SSH_HOST); first run now:"
	ssh $(SSH_HOST) '$(REMOTE_DIR)/$(PING_SCRIPT) | tee -a $(PING_LOG)'

# Install the static "temporarily unavailable" page on $(SSH_HOST). nginx
# serves it for 502/503/504 (see deploy/nginx/tb-backend.conf), i.e. while the
# container is down or restarting. Safe to re-run; it overwrites the file.
ERROR_PAGE     := deploy/nginx/503.html
ERROR_PAGE_DST := /usr/share/nginx/html/tb-503.html

install-error-page:
	@test -n "$(SSH_HOST)" || { echo "Set SSH_HOST, e.g. make install-error-page SSH_HOST=user@server"; exit 1; }
	scp $(ERROR_PAGE) $(SSH_HOST):$(ERROR_PAGE_DST)
	ssh $(SSH_HOST) 'chmod 644 $(ERROR_PAGE_DST)'
	@echo "Installed $(ERROR_PAGE_DST) on $(SSH_HOST)"

load:
	@test -f $(DIST_DIR)/$(IMAGE_FILE) || { echo "No image at $(DIST_DIR)/$(IMAGE_FILE)"; exit 1; }
	gunzip -c $(DIST_DIR)/$(IMAGE_FILE) | docker load

# Snapshot the media volume into $(BACKUP_DIR)/$(BACKUP_FILE) on the host.
# Mounted read-only so the running app can't be disturbed by the backup.
backup-media:
	mkdir -p $(BACKUP_DIR)
	docker run --rm \
		-v $(MEDIA_VOLUME):/data:ro \
		-v $(CURDIR)/$(BACKUP_DIR):/backup \
		alpine tar czf /backup/$(BACKUP_FILE) -C /data .
	@echo "Backed up media volume '$(MEDIA_VOLUME)' to $(BACKUP_DIR)/$(BACKUP_FILE)"

# Like backup-media, but writes a timestamped archive so snapshots never
# overwrite each other. The timestamp is evaluated on the host at run time.
backup-media-dated: STAMP := $(shell date +%Y-%m-%d_%H-%M-%S)
backup-media-dated:
	mkdir -p $(BACKUP_DIR)
	docker run --rm \
		-v $(MEDIA_VOLUME):/data:ro \
		-v $(CURDIR)/$(BACKUP_DIR):/backup \
		alpine tar czf /backup/media-$(STAMP).tgz -C /data .
	@echo "Backed up media volume '$(MEDIA_VOLUME)' to $(BACKUP_DIR)/media-$(STAMP).tgz"

# Restore the media volume from $(BACKUP_DIR)/$(BACKUP_FILE), replacing its contents.
# Stop the app first so nothing writes mid-restore.
restore-media:
	@test -f $(BACKUP_DIR)/$(BACKUP_FILE) || { echo "No backup at $(BACKUP_DIR)/$(BACKUP_FILE)"; exit 1; }
	docker run --rm \
		-v $(MEDIA_VOLUME):/data \
		-v $(CURDIR)/$(BACKUP_DIR):/backup \
		alpine sh -c "find /data -mindepth 1 -delete && tar xzf /backup/$(BACKUP_FILE) -C /data"
	@echo "Restored media volume '$(MEDIA_VOLUME)' from $(BACKUP_DIR)/$(BACKUP_FILE)"

# ---- Production database -> this machine -----------------------------------
# pull-db runs pg_dump on $(SSH_HOST) with the credentials from the server's
# own .env and streams the dump (custom format, compressed) into
# $(BACKUP_DIR)/db-<timestamp>.dump. Nothing is written on the server.
# restore-db loads a dump into the database of the LOCAL .env, replacing its
# contents. It takes the newest dump unless told otherwise:
#   make restore-db DUMP=backup/db-2026-12-24_12-00-00.dump
#   make restore-db CONFIRM=yes        -> skip the question
# The local pg_restore must be at least as new as the server's pg_dump.
DB_ENV_SCRIPT := deploy/db/pg-env.sh
DUMP ?= $(lastword $(sort $(wildcard $(BACKUP_DIR)/db-*.dump)))

pull-db: STAMP := $(shell date +%Y-%m-%d_%H-%M-%S)
pull-db:
	@test -n "$(SSH_HOST)" || { echo "Set SSH_HOST, e.g. make pull-db SSH_HOST=user@server"; exit 1; }
	@mkdir -p $(BACKUP_DIR)
	@out=$(BACKUP_DIR)/db-$(STAMP).dump; \
	 echo "Dumping the database on $(SSH_HOST)..."; \
	 if ssh $(SSH_HOST) 'sh -s -- $(REMOTE_DIR)/.env pg_dump -Fc -w' < $(DB_ENV_SCRIPT) > $$out.part && test -s $$out.part; then \
	   mv $$out.part $$out; \
	   echo "Wrote $$out ($$(du -h $$out | cut -f1))"; \
	 else \
	   rm -f $$out.part; echo "Dump failed: nothing saved"; exit 1; \
	 fi

# Refuses to run unless DB_HOST in the local .env is this machine, so a .env
# pointing at a remote database can never be overwritten by mistake.
restore-db:
	@test -n "$(DUMP)" || { echo "No dump in $(BACKUP_DIR)/: run make pull-db first"; exit 1; }
	@test -f "$(DUMP)" || { echo "No dump at $(DUMP)"; exit 1; }
	@sh $(DB_ENV_SCRIPT) .env sh -c ' \
	 case "$$PGHOST" in \
	   localhost|127.0.0.1|::1) ;; \
	   *) echo "Refusing to restore: DB_HOST in .env is \"$$PGHOST\", not this machine"; exit 1 ;; \
	 esac; \
	 if [ "$(CONFIRM)" != yes ]; then \
	   printf "Replace local database \"%s\" with %s? [y/N] " "$$PGDATABASE" "$$0"; \
	   read answer; \
	   [ "$$answer" = y ] || { echo "Aborted"; exit 1; }; \
	 fi; \
	 pg_restore --clean --if-exists --no-owner --no-privileges -w -d "$$PGDATABASE" "$$0" \
	 && echo "Restored \"$$PGDATABASE\" from $$0"' "$(DUMP)"
