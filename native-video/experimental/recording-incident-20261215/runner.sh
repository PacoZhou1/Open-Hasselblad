#!/system/bin/sh
set -u
cd "$1" || exit 88
shift
for n in $(seq 1 80); do [ ! -f go ] || break;sleep .1;done
[ -f go ] || exit 89
sh ../bounded.sh "$@" >task.log 2>&1
echo $? >status.rc
