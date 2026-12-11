# Open items

## QNX guest: sshd does not stay up (diagnosed, not fixed)

- Symptom: the stock OpenSSH `sshd` from QNX SDP 8.0 crashes at boot in the `mkqnximage` guest, so `ssh` to the
  guest is unavailable. DoIP (13400) and SOME/IP (30500) are unaffected; the demo and all tests use those.
- Findings (2026-12-10): it faults while loading the RSA host key (ed25519 loads, and `ssh-keygen` reads the same
  RSA key). With ed25519 only it fails in its own re-exec step: `recv_rexec_state: ssh_msg_recv failed`.
  Both faults are inside the QNX-supplied binary.
- Next steps to try: run `sshd -D -e -d` with `-r` (no re-exec) and an ed25519-only config on the guest serial
  console; collect `/data/var/dumper/sshd.core` and open it with the SDP's `ntox86_64-gdb`; compare with a
  newer SDP point release; try `mkqnximage --sshd-pregen=no` so the guest generates its own keys.
- Effect on native-API tests: 6 tests in `test_qnx_native_apis.py` need SSH and are skipped while this is open.
