#!/bin/ksh
# openSDV head unit supervisor: started from /boot/onboot, restarts the HU if it exits.
# Hub address: first line of /data/hu/hub_ip (default 192.168.1.15).
while [ ! -d /data/hu ]; do sleep 2; done
cd /data/hu || exit 1
while [ ! -x ./qnx_hu ]; do sleep 2; done
sleep 5
: > hu.log
while true; do
  HUB=192.168.1.15
  [ -r ./hub_ip ] && read HUB < ./hub_ip
  ./qnx_hu --hub $HUB >> hu.log 2>&1
  sleep 3
done
