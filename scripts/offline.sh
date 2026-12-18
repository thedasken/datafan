#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage : $0 {pack|up} ARCHIVE" >&2
    exit 2
fi

archive=$2
bundle_project=datafan-offline-images

case "$1" in
    pack)
        if [[ -d "$archive" ]]; then
            echo "Le chemin de l’archive désigne un répertoire : $archive" >&2
            exit 1
        fi

        # Compose requires these variables even when it only builds or pulls images.
        export AWS_ACCESS_KEY_ID=unused AWS_SECRET_ACCESS_KEY=unused POSTGRES_PASSWORD=unused
        bundle_compose=(docker compose --env-file /dev/null -p "$bundle_project")
        "${bundle_compose[@]}" pull --ignore-buildable
        "${bundle_compose[@]}" build api
        image_names=$("${bundle_compose[@]}" config --images)
        images=()
        while IFS= read -r image; do
            images+=("$image")
        done <<< "$image_names"

        temp_archive=$(mktemp -- "$archive.XXXXXX")
        trap 'rm -f -- "$temp_archive"' EXIT
        docker image save --output "$temp_archive" "${images[@]}"
        mv -f -- "$temp_archive" "$archive"
        ;;
    up)
        project_name=$(docker compose config | sed -n 's/^name: //p')
        docker image load --input "$archive"
        # Compose names the build-only API image after the destination project.
        docker image tag "$bundle_project-api" "${project_name:?Nom de projet Compose introuvable}-api"
        docker compose up -d --wait --no-build --pull never
        ;;
    *)
        echo "Usage : $0 {pack|up} ARCHIVE" >&2
        exit 2
        ;;
esac
