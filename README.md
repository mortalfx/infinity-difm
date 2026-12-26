# infinity-difm

DI.FM Premium internet radio for [Infinity Core](https://anantarultimate.com/infinity-core.html): your DI.FM channels
in **Live Radio**, with logos, genres and search.

It is an extension for the [Infinity Core API](https://anantarultimate.com/api.html) v1 (preview): a small program
that runs on your own network. Python standard library only, nothing to `pip install`.

> Unofficial. Not affiliated with or endorsed by DI.FM / AudioAddict or Anantar Ultimate. You need your own DI.FM
> Premium subscription.

## Features

- All DI.FM channels that have a stream (101 in December 2026). The list is refreshed once a day.
- Search by channel name, genre or description.
- Three qualities: 320 kbps MP3, 128 kbps AAC, 64 kbps AAC.
- The listen key and the quality are set inside Infinity Core, and the key is checked with DI.FM before it is saved.
- Asks for no permissions: it cannot see what you play, control playback or read your library.

## Requirements

- An Infinity Core that has **Settings › Extensions**, and its Owner profile to enable the extension.
- A DI.FM Premium subscription and its listen key.
- Python 3.9 or newer on a computer that stays on and can reach Infinity Core on port 8931.

It runs on Linux. macOS and Windows have not been tested.

## Install

```sh
git clone https://github.com/mortalfx/infinity-difm.git
cd infinity-difm
python3 difm_radio.py INFINITY_CORE_HOST
```

`INFINITY_CORE_HOST` is the name or IP address of the computer that runs Infinity Core. Add a port after it if yours
does not use 8931. This is the extension port, not the port of the web page.

Then, in Infinity Core:

1. Open **Settings › Extensions**, find **DI.FM channels** and press **Review › Enable**.
2. Open **Settings** on the same row, enter your DI.FM listen key and choose the quality.
3. Open **Radio**.

Enter the key before you open Radio: Infinity Core may reuse an earlier answer for up to an hour.

**Where is the listen key?** Sign in on [di.fm](https://www.di.fm) and look for the hardware player address in your
settings. The key is the part after the question mark, letters and digits only. Treat it like a password.

### Run it as a service (Linux, systemd)

The unit expects the repository in `~/infinity-difm`. Put your Infinity Core address in `infinity-difm.service`, then:

```sh
mkdir -p ~/.config/systemd/user
cp infinity-difm.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now infinity-difm
loginctl enable-linger   # keep it running when you are not logged in
```

Logs: `journalctl --user -u infinity-difm`

## Good to know

- **60 stations per answer.** That is the API's limit. Radio first shows the 60 most popular channels; search finds
  the rest.
- **Changes can take up to an hour to show**, for example a new quality, because Infinity Core reuses answers.
- **The country filter does not apply.** DI.FM is worldwide, so its channels are listed for every country.

## Privacy

- The listen key is stored on the computer that runs the extension, in `~/.config/infinity-difm/settings.json`,
  readable only by your user on Linux.
- Infinity Core receives station addresses that contain the key, because it plays the streams itself. DI.FM receives
  the key when it is checked and when a channel plays.
- The key is never written to the log. Your radio search words are logged locally.
- The extension connects only to your Infinity Core and to DI.FM's servers (`listen.di.fm`, `api.audioaddict.com`).
  It has no analytics and sends nothing to its author.

To remove everything, press **Remove** in Infinity Core, stop the program and delete `~/.config/infinity-difm`.

## Troubleshooting

| What you see | What to do |
|---|---|
| The extension is not in the list | Check the address, and that port 8931 is reachable from this computer |
| "Enter your DI.FM listen key in Settings" | Step 2 above |
| "DI.FM does not accept this listen key" | Copy the key again, and check that your Premium subscription is active |
| Channels are missing or show an old quality | Wait up to an hour, or search for the channel by name |
| `the Core's key changed` in the log | If you reinstalled Infinity Core, delete `HOST_PORT.json` in `~/.config/infinity-difm`, start again and press Enable |

## Development

```sh
python3 -m unittest discover -s tests
```

`DIFM_RADIO_STATE` sets another folder for the saved state. The API is a preview and can still change; see its
[changelog](https://github.com/tekchansin/Infinity-Core-API/blob/main/spec/CHANGELOG.md).

`infinity_core_api.py` is the unmodified Python SDK 0.9.0 from
[Infinity-Core-API](https://github.com/tekchansin/Infinity-Core-API), under the MIT licence in
`LICENSE.infinity-core-api`.

## License

[MIT](LICENSE)
