#!/bin/sh
set -eu
export HOME=/tmp
export MAVEN_CONFIG=/tmp/.m2
mkdir -p /tmp/project /tmp/m2
cp -R /input/. /tmp/project/
cp -R /opt/m2/. /tmp/m2/
cd /tmp/project

status=0
mvn -o -B -ntp -Dstyle.color=never -Dmaven.repo.local=/tmp/m2 test || status=$?
for report in target/surefire-reports/TEST-*.xml; do
    [ -f "$report" ] || continue
    cp -- "$report" /reports/
done
exit "$status"
