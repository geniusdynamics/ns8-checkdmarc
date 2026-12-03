#!/bin/bash

#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

# Two images:
# - checkdmarc-app: Python with the checkdmarc library, the API and
#   scheduler of this module (app/checkdmarc_app) and the upstream web
#   frontend (app/Containerfile);
# - checkdmarc: the NS8 module (imageroot, the UI). It refers to the app
#   image of the same tag in org.nethserver.images.

set -e

images=()
repobase="${REPOBASE:-ghcr.io/geniusdynamics}"
reponame="checkdmarc"
# renovate: datasource=npm packageName=corepack
corepack_version=0.36.0

echo "Building the application image..."
buildah build --layers --force-rm --tag "${repobase}/${reponame}-app" app
images+=("${repobase}/${reponame}-app")

container=$(buildah from scratch)

if ! buildah containers --format "{{.ContainerName}}" | grep -q nodebuilder-checkdmarc; then
    echo "Pulling NodeJS runtime..."
    buildah from --name nodebuilder-checkdmarc -v "${PWD}:/usr/src:Z" docker.io/library/node:26.13.1-slim
    buildah run nodebuilder-checkdmarc sh -c "npm install -g corepack@${corepack_version} && corepack enable"
fi

echo "Build static UI files with node..."
buildah run \
    --workingdir=/usr/src/ui \
    --env="NODE_OPTIONS=--openssl-legacy-provider" \
    nodebuilder-checkdmarc \
    sh -c "yarn install && yarn build"

buildah add "${container}" imageroot /imageroot
# The result store and summary code of the app, for the actions and the
# metrics export (standard library only)
buildah add "${container}" app/checkdmarc_app/__init__.py /imageroot/pypkg/checkdmarc_app/__init__.py
buildah add "${container}" app/checkdmarc_app/store.py /imageroot/pypkg/checkdmarc_app/store.py
buildah add "${container}" app/checkdmarc_app/summary.py /imageroot/pypkg/checkdmarc_app/summary.py
buildah add "${container}" ui/dist /ui
# Authorizations: Traefik routes; the reader role of the modules whose
# domains can be monitored (sync_sources)
buildah config --entrypoint=/ \
    --label="org.nethserver.authorizations=traefik@node:routeadm kumomta@any:reader parsedmarc@any:reader mail@any:reader mailcow@any:reader carbonio@any:reader postal@any:reader dnshelper@cluster:dnsreader" \
    --label="org.nethserver.tcp-ports-demand=2" \
    --label="org.nethserver.rootfull=0" \
    --label="org.nethserver.min-core=3.20.1" \
    --label="org.nethserver.images=${repobase}/${reponame}-app:${IMAGETAG:-latest}" \
    "${container}"
buildah commit "${container}" "${repobase}/${reponame}"
images+=("${repobase}/${reponame}")

if [[ -n "${CI}" ]]; then
    printf "images=%s\n" "${images[*],,}" >> "${GITHUB_OUTPUT}"
else
    printf "Publish the images with:\n\n"
    for image in "${images[@],,}"; do printf "  buildah push %s docker://%s:%s\n" "${image}" "${image}" "${IMAGETAG:-latest}" ; done
    printf "\n"
fi
