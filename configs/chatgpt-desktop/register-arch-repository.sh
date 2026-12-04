#!/bin/bash
# DERIVATIVE: registration-only adaptation of install-arch.sh; see README.md.
# Never performs a pacman transaction or a system upgrade.
set -euo pipefail

if [[ $# != 0 ]]; then
  echo "Usage: sudo bash $0" >&2
  exit 1
fi
repository_url='https://persistent.oaistatic.com/codex-app-prod/linux'
package_name='chatgpt'
if [[ $EUID != 0 ]]; then
  echo "Run this script with sudo: sudo bash $0" >&2
  exit 1
fi
for command in pacman-key curl gpg uname omarchy; do
  command -v "$command" >/dev/null || {
    echo "Missing $command; install pacman, curl, gnupg, and coreutils before continuing." >&2
    exit 1
  }
done

temporary=$(mktemp -d)
trap 'rm -rf "$temporary"' EXIT
architecture=$(uname -m)
case "$architecture" in
  x86_64|aarch64) ;;
  *) echo 'Unsupported architecture.' >&2; exit 1 ;;
esac
versions=(26.1123.101703 26.1123.92249 26.1123.91003)
# The current reviewed set is authoritative for every fallback candidate.
expected_fingerprints='3BFA0E4AE8B8CC16A2D9BA684A3B4A566C4660E4'
verification_home="$temporary/verification"
mkdir -m 0700 "$verification_home"
selected=''
for version in "${versions[@]}"; do
  candidate="$temporary/$version"
  mkdir "$candidate"
  unavailable=0
  for relative_path in \
    "arch/$version/repository-signing-key.gpg" \
    "arch/$version/$architecture/openai-$package_name.db" \
    "arch/$version/$architecture/openai-$package_name.db.sig"; do
    if status=$(curl --proto '=https' --tlsv1.2 --connect-timeout 15 -fL \
      --write-out '%{http_code}' -o "$candidate/${relative_path##*/}" "$repository_url/$relative_path"); then
      continue
    else
      curl_exit=$?
    fi
    case "$curl_exit:$status" in
      22:404|22:410|22:408|22:429|22:5??|5:*|6:*|7:*|18:*|28:*|52:*|56:*)
        echo "Release $version is unavailable; trying the next published release." >&2
        unavailable=1
        break ;;
      *) echo "Download failed for $relative_path; not falling back. No changes were made." >&2; exit 1 ;;
    esac
  done
  if [[ $unavailable == 1 ]]; then continue; fi

  if ! fingerprints=$(gpg --homedir "$verification_home" --batch --show-keys --with-colons "$candidate/repository-signing-key.gpg" |
    awk -F: '$1 == "pub" { primary=1 } $1 == "sub" { primary=0 } $1 == "fpr" && primary { print $10; primary=0 }' |
    LC_ALL=C sort); then
    echo 'Invalid OpenAI signing-key bundle; not falling back. No keys imported.' >&2
    exit 1
  fi
  if [[ $fingerprints != "$expected_fingerprints" ]]; then
    echo 'OpenAI repository signing-key fingerprint mismatch; not falling back. No keys imported.' >&2
    exit 1
  fi
  gpg --homedir "$verification_home" --batch --import "$candidate/repository-signing-key.gpg"
  if ! gpg --homedir "$verification_home" --batch --no-auto-key-retrieve --no-auto-key-import \
    --verify "$candidate/openai-$package_name.db.sig" "$candidate/openai-$package_name.db"; then
    echo 'OpenAI release signature verification failed; not falling back. No keys imported or configuration changed.' >&2
    exit 1
  fi
  selected="$candidate"
  if [[ $version != "${versions[0]}" ]]; then
    echo "Using previously published release $version." >&2
  fi
  break
done
if [[ -z $selected ]]; then
  echo 'No compatible published release is available. Files may still be propagating. No changes were made; download the installer again and retry shortly.' >&2
  exit 1
fi

sources_file="/etc/pacman.d/openai-$package_name.conf"
cat >"$temporary/repository.conf" <<EOF
### THIS FILE IS AUTOMATICALLY CONFIGURED ###
# Remove it and its Include line to opt out of automatic package updates.
[openai-$package_name]
SigLevel = Required DatabaseRequired TrustedOnly
Server = $repository_url/arch/\$arch
EOF
if [[ -e $sources_file ]] && ! cmp -s "$sources_file" "$temporary/repository.conf"; then
  echo "Not replacing existing pacman configuration: $sources_file" >&2
  exit 1
fi
pacman-key --init
pacman-key --add "$selected/repository-signing-key.gpg"
while IFS= read -r fingerprint; do
  pacman-key --lsign-key "$fingerprint"
done <<<"$expected_fingerprints"
install -m 0644 "$temporary/repository.conf" "$sources_file"
include_line="Include = $sources_file"
if ! grep -qxF "$include_line" /etc/pacman.conf; then
  printf '\n%s\n' "$include_line" >>/etc/pacman.conf
fi
echo "OpenAI signed repository registered. No packages installed or upgraded."
