#!/bin/sh
# openSDV Hypervisor host startup — based on QNX SDP 8.0 startup.sh
# Change from standard: devb-ahci replaces devb-eide (required for KVM + q35 AHCI)
# Added at end: qvm-start.sh to launch ECU and HMI guests

. /proc/boot/build/options

umask 022

echo "---> Starting slogger2"
 slogger2 -U 21:21
waitfor /dev/slog

echo "---> Starting PCI Services"
 pci-server --aspace-enable --config=/proc/boot/pci_server.cfg
waitfor /dev/pci/server_id_1
chmod a+rx /dev/pci/server_id_1

 devc-ser8250 -e

on  -d -t /dev/ser1 ksh -l

echo "---> Starting fsevmgr"
 fsevmgr

# KVM+q35 fix: use devb-ahci (ICH9 AHCI) instead of devb-eide (IDE fails under KVM)
echo "---> Starting devb (AHCI)"
  devb-ahci cam user=20:20 blk cache=64M,auto=partition,vnode=2000,ncache=2000,commit=low
waitfor /dev/hd0

echo "---> Mounting file systems"
mount_fs.sh
if [ ! -e /system ]; then
    echo No system file system, giving up.
    exit 1
fi

 random -U 22:22 -s /data/var/random/rnd-seed
waitfor /dev/random
 pipe -U 24:24
waitfor /dev/pipe
 devc-pty -U 37:37
 dumper -U 30:30 -d /data/var/dumper -M 1000 -D cores

echo "---> Starting Networking"
 io-sock -m phy -m pci -m usb -d vtnet_pci
start_net.sh

echo "---> Starting sshd"
if [ ! -f /data/var/ssh/ssh_host_rsa_key ]; then
    ssh-keygen -q -t rsa -N '' -f /data/var/ssh/ssh_host_rsa_key
    chown 0:0 /data/var/ssh/ssh_host_rsa_key*
fi
if [ ! -f /data/var/ssh/ssh_host_ed25519_key ]; then
    ssh-keygen -q -t ed25519 -N '' -f /data/var/ssh/ssh_host_ed25519_key
    chown 0:0 /data/var/ssh/ssh_host_ed25519_key*
fi
 /system/bin/sshd -f /system/etc/ssh/sshd_config

 qconn

echo "---> Starting misc"
 mqueue

# Execute the post startup script (openSDV host ECU services)
 /system/etc/startup/post_startup.sh

echo "---> Starting QVM guest domains (SDV star topology)"
 /proc/boot/qvm-start.sh
