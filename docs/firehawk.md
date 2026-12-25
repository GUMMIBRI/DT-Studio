# Browse Firehawk and AMPLIFi models

Use **DT CFW Builder 0.2.1** on Windows. No amp, MIDI connection or flash is needed. Bring your own firmware files. The [Line 6 download page](https://line6.com/software/) is the starting point for original files.

## Open a library

1. Put your original **DT firmware 2.00** and one of the files below in the same folder as DT-CFW-Builder.exe. A **Firmware** subfolder also works. You can skip moving files if you use **Browse**.
2. Launch the builder and click your DT model and chassis. Choose **Open stock** or **Browse for firmware** to open the matching DT .vaf file. The first screen expects a DT file.
3. Click **Sources**. The last row is for Firehawk and AMPLIFi. Click **Check app folder** to look again, or **Browse** on that row to choose a .tmf file anywhere. Check the paths and click **Use these sources**. Your choice is remembered on this computer.
4. In **Models**, click **Firehawk**. This tab also shows AMPLIFi TT when that file is selected. Click any entry for its file size, stage settings count, number of control curves and total points. Scroll the list or search by model name. Try **5150 II**, **Ecstasy** or **X88R**.
5. For an HD model with a corresponding DT name, click **Show DT original**. That selects the DT library entry without editing a slot. Review it and click **Place in selected slot** only if you want that original DT sound.

## Compare Firehawk and POD Farm

1. On **Sources**, choose your Firehawk or AMPLIFi file. To check POD Farm too, choose your installation or its resource folder in the POD Farm row. Click **Use these sources**.
2. On **Models**, click **Compare files**. The first row shows Mississippi Criminal. Pick a different row to see its settings. Selecting one of the 13 supported models before opening the window starts on that model.
3. Use **Choose sources** to change files, then click **Compare files** again. Close the window or press Esc when done. No amp or MIDI cable is needed.

### Reading the results

- **Firehawk or AMPLIFi** shows the source record in bytes. **POD Farm** shows the byte count of the resource linked to that exact catalog name. A dash means it was unavailable. Different sizes across packages show as **Varies**.
- **Curves found** counts the complete control tables found directly inside the best matching POD Farm resource, checking both byte orders. The test uses tables with at least nine words and three different values. Zero means the tables were not found in that form. It does not identify the encoding or prove a model is missing.
- **HD estimate** counts eight bytes per setting, control descriptor and table point. It excludes additional model fields and routing. The stock preamp size is a reference. Some existing linked builds move data between Normal and Low Volume storage. This check cannot approve an import or predict the sound.
- A shared name or an identical table does not establish processing compatibility. No models are added or changed. All checks run locally.

For example, Mississippi Criminal has 68 settings, 33 curves and 567 points, giving 5,344 bytes by this estimate. Its original 10,876-byte Firehawk record and 33,968-byte POD Farm resource are different formats. Stage identification and output levels remain unverified.

## Supported files

| Choose one source | Original filename | Entries shown |
|---|---|---:|
| Firehawk FX 1.30 | `Firehawk_FX_v1_30_00.tmf` | 112 |
| Firehawk 1500 1.30 | `Firehawk_1500_v1_30_00.tmf` | 112 |
| AMPLIFi TT 2.61 | `ToneMatchDesktop_v2_61_00.tmf` | 83 |

The reader checks the file contents against the supported versions. The counts include variants and exclude Bypass. They describe the entries in this firmware directory, so they may differ from marketed amp counts. Other firmware versions and PODxt files are outside this reader's scope.

**If you see the wrong library**, open Sources and use the last Browse button to switch files. The builder uses one .tmf at a time. Saved selections take priority at launch. Check app folder looks beside the running app and in Firmware. It leaves any selections it cannot replace alone.

## What the labels mean

| Label | Meaning |
|---|---|
| Yes | DT or HD source passes the current slot checks. |
| Link | Several positions change together. Review the affected slots first. |
| Inspect | The reader found a Firehawk or TT record. DT conversion remains experimental and placement is disabled. |
| Name only | The source supplied a catalog entry without a usable DT model. |

**Mississippi Criminal** has 68 stage settings and 33 curves containing 567 points in these files. The reader shows those counts. It does not generate a 5150 II for the DT. A shared model name does not prove that audio processing or levels match. Dragging an Inspect entry cannot change a project. Use **Fits slot** on the All, DT or HD tabs to hide unavailable entries.

## For developers

[firehawk.py](../firehawk.py) validates the original file, reads the model directory and counts parameters and control tables. It returns metadata only. [test_firehawk.py](../test_firehawk.py) checks file selection, rejects unsupported input, checks record counts when the original files are present and exercises the placement guard. Keep original firmware and extracted audio data out of contributions.

[Back to DT Studio](../README.md) · [Support GUMMIBRI on Ko-fi](https://ko-fi.com/gummibri)
