# Frame sources

Use an authorized Minecraft test session. Capture only the intended window or VM console. Refresh the source for every stage.

## File import

Save a fresh PNG, JPEG, or PPM using your OS screenshot tool or an existing capture integration. Pass `--image PATH` and the appropriate `--image-kind` to `snapshot`. On Windows, Snipping Tool can save a selected window. On Linux, use the screenshot tool available in your desktop session. For an existing remote capture integration, transfer the file without changing its source modification time and account for clock skew.

The collector decodes the first frame and writes an RGB PNG. The byte limit is 50 MiB and the pixel limit is 40 megapixels. Source file age is a freshness check. Confirm the session and liveness by opening the resulting image.

## libvirt

Install `virsh` separately. Use an existing authorized connection. For a local user session, the arguments may be `--libvirt "Minecraft Demo" --uri qemu:///session --screen 0`. Use a log-only snapshot if the guest console is unavailable.

## VirtualBox

Install `VBoxManage` separately and add its executable directory to your PATH. Pass `--virtualbox "Minecraft Demo" --screen 0` for the first display of an authorized, already-running VM.

Both VM arguments produce `vm-console` evidence. A display can show a login screen, an unrelated window, or a headless server. Open the frame before using it as evidence.
