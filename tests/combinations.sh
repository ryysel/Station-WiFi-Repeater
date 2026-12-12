#!/bin/sh
# Parse iw output only. No calls to an actual radio or firewall.
set -eu
. "$(dirname "$0")/../controller/interfaces"
select_mode() { printf 'valid interface combinations:\n  * %s\n' "$1" | combination || echo unsupported; }
[ "$(select_mode '#{ managed, AP } <= 1, #{ P2P-client, P2P-GO } <= 1, total <= 3, #channels <= 2')" = go ]
[ "$(select_mode '#{ managed, AP, P2P-GO } <= 2, total <= 2, #channels <= 1')" = ap ]
[ "$(select_mode '#{ managed } <= 1,
     #{ AP } <= 1,
     total <= 2, #channels <= 1')" = ap ]
[ "$(select_mode '#{ managed, AP } <= 1, #{ monitor } <= 1, total <= 2, #channels <= 1')" = unsupported ]
[ "$(select_mode '#{ managed } <= 2, total <= 2, #channels <= 1
    * #{ AP } <= 2, total <= 2, #channels <= 1')" = unsupported ]
[ "$(select_mode '#{ managed, AP/VLAN } <= 2, total <= 2, #channels <= 1')" = unsupported ]
echo 'PASS: AP, GO and unsupported combinations'
