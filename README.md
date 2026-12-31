# Media Workshop for Home Assistant

A development preview for people who already run a compatible **Media Workshop**
application. This community integration monitors one installation over local
HTTPS. The application is separate, privately developed and unavailable for
general installation. This repository contains only the companion. It is
maintained by [@moffittb](https://github.com/moffittb).

## What you get

One device with twelve read-only entities reports availability, worker
ownership, pending jobs, queue pause, execution phase, progress, speed,
time remaining, free storage, storage health, dependency health and the
latest attempt outcome. The companion polls every 15 seconds. Idle or
unknown measurements can be blank. No media titles are exposed. Controls are optional.

## Before installing

- Use Home Assistant Core 2026.12.3 or later with the built-in Marketplace.
  The tested baseline is 2026.12.3. Later versions are unverified.
- You need administrator access, a trusted Home Assistant interface and
  Media Workshop observation API v1 with guided pairing enabled.
- Back up Home Assistant and review this community code. Installing a
  custom integration runs third-party code inside Home Assistant.
- Allow a direct local connection from the intended Home Assistant source
  to the selected Workshop port. Never expose either service to the internet.

## Installation and pairing

1. In **Settings → Marketplace → Add from link**, connect GitHub if prompted.
   Enter `moffittb/ha-media-workshop`. Choose Integration if asked.
   Review the source and version. For a preview use **Install another version**
   if necessary. Install and follow any restart instructions.
2. In Media Workshop, open **Admin → Integrations**. Confirm the permitted
   address and access settings. Name the client and copy a private invitation.
3. Open the setup prompt or choose **Settings → Devices & services →
   Add integration → Media Workshop**. Paste the invitation directly within
   five minutes. Never use an invitation sent by somebody else.
4. Compare the full installation and client identifiers in both applications.
   Reject any mismatch. Enter the displayed code in Workshop, approve
   read-only monitoring and finish in Home Assistant. Clear clipboard history.
5. Check recent contact and the device's readings. No download is necessary.

## Maintenance and privacy

If unavailable, check the listening address, source, port, clock and
certificate status. Never bypass certificate verification. Stop and investigate
unexpected identity changes. Cancel an interrupted request and start again.
For planned rotation use **Rotate** in Workshop and **Reconfigure** in Home
Assistant. For suspected exposure revoke immediately and investigate before
reauthenticating. Protect Home Assistant storage and backups. Aggregate
activity can persist in history, statistics, logs, notifications and traces.

Back up before updates. Confirm the same device reconnects afterwards.
Revoke the client in Workshop before removing the Home Assistant entry and
uninstalling the repository in Marketplace. Removing the component alone
does not revoke access.

## Support and development

Report reproducible problems via [Issues](https://github.com/moffittb/ha-media-workshop/issues).
Never post credentials, invitations, codes, unredacted logs, network details
or personal media information. Support is experimental. Home Assistant does
not maintain or endorse this project.

Run the synthetic checks from the repository root with
`python3 -B -m unittest discover -s tests`. The companion uses libraries
supplied by Home Assistant. No application code or third-party libraries
are bundled. See [LICENSE](LICENSE) for companion licensing.

## Release notes • 0.2.0b2

Monitoring remains the default. Existing entries retain their identities.
New administrator actions need a compatible owner application supporting
signed operations. Update that application first. Verify monitoring before
adding the optional Media Workshop Card 0.1.0-beta.1 or granting access.

In Home Assistant choose Configure on the entry. Transfer the full public
proof to Admin → Integrations → Manage signed access for the same client
in the trusted local application. Choose only needed grants. Transfer the
public response key directly back to the same flow. Never use relayed keys.
Changing a grant replaces the binding and resets the HA profile preference.

Use access for current grants and revision. Queue detail permits queue.
Separate permissions gate pause and resume, cancel, move and the profiles
and select_profile actions. Cancellation and movement require queue detail.
Use the returned job version for cancellation and queue revision for other
queue writes. Check state after uncertain results. Never retry automatically.
Profile preference is local to this client. No submission or retry is provided.

HA system automations can delegate these rights. Review all scripts,
dashboard resources and users. A relay can read job identifiers and
profile captions or delay delivery. Signatures protect integrity. Traces
and backups can retain activity. Withdraw signed access in the owner
application before rollback. Check observation, then restore the earlier
companion and matching HA backup if required. Never restore revoked grants.
