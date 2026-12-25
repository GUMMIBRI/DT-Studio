# DT Studio

Two standalone Windows apps for Line 6 DT25 and DT50 amplifiers running firmware 2.00. Both read the same local model list. Nothing connects to MIDI at launch.

| Download | What it does |
|---|---|
| [DT Live](https://github.com/GUMMIBRI/DT-Studio/releases/download/v0.2.1/DT-Live.exe) | Shows Normal and Low Volume voices, saves EQ presets and edits the connected amp over MIDI. |
| [DT CFW Builder](https://github.com/GUMMIBRI/DT-Studio/releases/download/v0.2.1/DT-CFW-Builder.exe) | Builds a 30-slot bank, sets up two rows of voices and exports experimental offline firmware files. |

**Experimental preview.** Each download runs on its own. No installer or Python is needed for the Windows builds. They are unsigned. See the [release](https://github.com/GUMMIBRI/DT-Studio/releases/tag/v0.2.1) for checksums. The new MIDI save routines have been tested in simulation only. No updater is included. Offline validation does not guarantee that a custom image will boot, sound right or be recoverable. A failed firmware update can leave the amplifier unusable.

## New in 0.2.1

**Compare files** checks 13 models across your selected Firehawk or AMPLIFi firmware and POD Farm installation. See which names and control curves match, how much space the settings might need, and what is still unverified. Open **Models → Compare files** with the amp disconnected. No project changes are made.

**[Browse Firehawk and AMPLIFi models](docs/firehawk.md)** without connecting an amp. Inspect the record size, settings and control curves in your own file. **Inspect** means the model is available for study only. Mississippi Criminal, Bomber X-TC and Angel P-Ball cannot yet be installed on DT amps.

## First run

Put your original firmware files beside the EXE or in a folder named **Firmware** next to it. You can also use **Browse for firmware**. Leave the original filenames intact for automatic discovery. Studio also checks Downloads and Desktop. No account or network connection is required.

1. Choose the chassis. DT25 Head, DT25 1×12, DT50 Head, DT50 1×12 and DT50 2×12 are supported. Match the amplifier chassis regardless of external cabinet.
2. Select the matching firmware file. Use **Open stock** for an unmodified amplifier if Studio finds the original. For custom firmware choose the exact file installed on the amp.
3. In DT Live, use **Mark installed** only when the file matches your amp. This stores a local copy and clears old slot assignments. The two apps share one saved bank per chassis. Check the file when moving between two amps of the same type.
4. Open **All 30 slots** to compare the Normal preamps and Low Volume full models. Gold indicates changes from stock. Select **Line 6 names** to switch labels.

The MIDI connection reports slot numbers and some settings. The firmware file supplies model names through parameter and processing fingerprints. MIDI cannot verify a firmware image or enumerate custom names. The mode switch may be unreported. Unknown records remain unidentified. If a file changes outside Studio, open it and update the saved bank.

## Build a bank with the mouse

In **DT CFW Builder**, use **Sources** to browse to original DT firmware, POD HD firmware, a local POD Farm installation or a Firehawk / AMPLIFi TT file. Original files are required and are not distributed here.

1. **Models** starts with 30 populated pairs. Choose Normal or Low Volume. Click a slot and a model, then click **Place in selected slot**. Dragging also works. Use **Fits slot** to hide incompatible models. Review any linked changes. Original DT references always point to the stock library.
2. **Normal** shows A I–IV and B I–IV. Select a voice and click a model, or drag a model onto a voice. Select Keep to leave a parameter alone. Off disables the amp model. Set drive, channel volume, power settings and reverb. Click a numeric value to reset the corresponding slider. Use **Lock EQ** to keep bass, mid, treble and presence. A voice can have its own EQ even when another voice uses the same model. The DT50 includes switchable 12AX7 boost in Normal mode.
3. **Low Volume** follows the corresponding Normal setup until customized. The same number can sound different in each mode. The Low Volume row uses the other half of the bank. **Follow Normal** restores inheritance. Boost is omitted.
4. **Save** creates a dated project and two voice sessions under Documents / DT Studio / Projects. **Build** creates the experimental image, inspection report, project and sessions under Builds when the model bank differs from stock. Keep the files together. Settings-only edits require no firmware update. Use **Load project** in DT Live with the same bank.

The original P25 HD500X 2.62 file supplies supported HD imports. P26 HD Pro X 2.62 is a name catalog, with P25 still required for routing. **Name only** entries, including POD Farm, are for identification. There is no POD Farm audio conversion or pack activation here. The builder verifies supported records and checks the stock round trip. It never flashes hardware.

## Edit and recall voices

- First turn Master down and put the amplifier in standby. Close other MIDI editors. Connect a bidirectional MIDI interface, choose both ports, click **Connect**, then **Read A + B**. **Voice map** can scan all eight by switching the amp. Use the proper speaker load and follow the amp manual.
- Green and blue rows select Normal and Low Volume drafts. Navigation does not send a switch or a knob change. The selected row does not change the physical volume mode. Check the amp before sending.
- **Lock EQ** remembers the four tone controls locally for a voice. Unlocked controls start at noon (64). If a previous lock exists, adjusting it without saving leaves the prior preset intact. The displayed draft can differ from the physical knobs. Use **Recall with EQ** to select the voice and apply its stored EQ. **Recall only** sends no EQ.
- **Save voice to amp** and **Save all 8** review pending settings for the selected mode, switch and confirm each target, send the chosen fields, then check replies. Empty drafts are skipped. A failed operation can leave partial changes. Check the actual panel after any interruption. Missing responses are reported. **Enable live edits** is a separate opt-in for immediate changes to the active voice. Global controls affect the whole amplifier.
- The two rows are software setups. The amplifier shares voice numbers and some channel controls between modes. Applying a different row may replace earlier hardware assignments. The [DT MIDI guide](https://line6.com/media/dt50/DT_MIDIGuide_v2_0_RevA_English.pdf) describes the per-voicing settings. Hardware-only recall of independent channel EQ is unconfirmed. Keep the local project and locks.
- **Save session** saves the current row. **Load project** imports both rows from the builder. Local saved firmware and EQ locks live under %LOCALAPPDATA% / DT Studio / Banks. Neither app uploads your files.

## Build and test

Use Python 3.11 with Tk on Windows. In a fresh checkout run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m unittest -v test_offline test_firehawk
.\.venv\Scripts\python.exe build.py
```

The output is under dist, including SHA256SUMS.txt. Optional file tests use local copies of the supported Firehawk and AMPLIFi firmware. The offline suite uses simulated MIDI. The optional GUI integration test needs the original DT25 Head 2.00 file in Downloads or Desktop and exercises HD import when the matching P25 is present. Tests use temporary profiles.

This is an independent project. Line 6 and the model and amplifier names belong to their respective owners. See [Line 6’s model reference](https://kb.line6.com/all-hd-amp-models-in-order-including-hd-model-packs), the [DT MIDI guide](https://line6.com/media/dt50/DT_MIDIGuide_v2_0_RevA_English.pdf) and [Rolf Meyerhoff’s DT Edit](https://github.com/rome2/dtedit) for background. Third-party notices are in [notices](notices).

<!-- gummibri-kofi -->
## Support GUMMIBRI

If DT Studio helps you dial in your amp, you can [buy GUMMIBRI a coffee on Ko-fi](https://ko-fi.com/gummibri). Support is optional.

[<img src="docs/support/kofi.svg" alt="Scan to support GUMMIBRI on Ko-fi" width="160" height="160">](https://ko-fi.com/gummibri)
<!-- /gummibri-kofi -->
