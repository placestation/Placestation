#!/bin/bash
# Fast OpenPnP launcher (macOS and Linux / Raspberry Pi).
# - Rebuilds only when the source is newer than the built jar (the old launcher
#   ran a full Maven build on every start).
# - ZGC: low-pause garbage collector, removes most of the small UI freezes.
# - AppCDS: the first run after a build records the loaded classes; later runs
#   start faster from that archive.
# Override the heap with OPENPNP_XMX=1g (e.g. on a Raspberry Pi).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
JAR="$ROOT/target/openpnp-gui-0.0.1-alpha-SNAPSHOT.jar"
CDS="$HOME/.openpnp2/openpnp-cds.jsa"
XMX="${OPENPNP_XMX:-2g}"

cd "$ROOT"
if [ ! -f "$JAR" ] || [ -n "$(find src pom.xml -newer "$JAR" -print -quit 2>/dev/null)" ]; then
  echo "Source changed since last build, building..."
  mvn -q -DskipTests package || { echo "Build failed"; exit 1; }
  rm -f "$CDS" 2>/dev/null || mv -f "$CDS" "$CDS.old" 2>/dev/null
fi

OPTS=(--add-opens=java.base/java.lang=ALL-UNNAMED
      --add-opens=java.desktop/java.awt=ALL-UNNAMED
      --add-opens=java.desktop/java.awt.color=ALL-UNNAMED
      -Xms256m -Xmx"$XMX" -XX:+UseZGC -Xshare:auto)

if [ -f "$CDS" ] && [ "$CDS" -nt "$JAR" ]; then
  OPTS+=(-XX:SharedArchiveFile="$CDS")
else
  OPTS+=(-XX:ArchiveClassesAtExit="$CDS")
fi

case "$(uname)" in
  Darwin) OPTS+=(-Xdock:name=OpenPnP -Dapple.awt.application.appearance=system) ;;
esac

exec java "${OPTS[@]}" -jar "$JAR"
