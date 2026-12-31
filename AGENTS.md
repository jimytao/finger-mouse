# Guide for AI assistants

You are probably here because someone asked you to install Finger Mouse on their computer. Follow the steps below in order. Reply in the language the person uses.

Finger Mouse controls Windows with hand gestures seen by a webcam. It is a Python program that runs from its own folder. It needs no administrator rights and changes no Windows settings.

If you can't run commands on the person's computer, give them the commands one at a time and wait for the result of each.

## Rules

- Ask only the questions in step 1. Use the defaults for everything else.
- Do not start `control.bat` yourself. It really moves the mouse and switches windows. Let the person start it.
- Do not turn off antivirus, SmartScreen or any other protection, and do not ask for administrator rights.
- If a step fails, read the error, check the table at the end, and tell the person what happened. Do not skip the step.

## Step 1: Ask the person

Ask these together, with the defaults:

1. **Which folder?** Default: `%USERPROFILE%\FingerMouse`. Prefer a path with English letters only. Avoid OneDrive folders and `Program Files`.
2. **Is it OK to download about 400 MB?** This includes the tool `uv` and its own copy of Python, if the computer has no `uv` yet.
3. **Do they want a desktop shortcut?** Default: yes.
4. **Can you turn the camera on for a few seconds to test it?** Pictures stay in memory. They are not saved or uploaded.

## Step 2: Check the computer

Run everything in PowerShell.

```powershell
[Environment]::OSVersion.Version          # needs 10.0 or higher
$env:PROCESSOR_ARCHITECTURE               # AMD64 is tested, ARM64 is not
Get-PnpDevice -Class Camera,Image -Status OK -ErrorAction SilentlyContinue | Select-Object FriendlyName
Get-Command uv -ErrorAction SilentlyContinue
```

If there is no camera, stop and tell the person that a webcam is needed.

## Step 3: Install uv if it is missing

`uv` downloads the right Python by itself, so the person does not have to install Python.

```powershell
winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements
$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')
uv --version
```

If `winget` is missing, ask the person to install Python 3.12 or newer from <https://www.python.org/downloads/> and tick **Add python.exe to PATH**. `setup.bat` uses that Python when there is no `uv`.

## Step 4: Download the program

Set `$dir` to the folder from step 1. The command stops if that folder already has files in it, so nothing is overwritten.

```powershell
$dir = "$env:USERPROFILE\FingerMouse"
if ((Test-Path $dir) -and (Get-ChildItem $dir -Force)) { throw "$dir is not empty" }
$tmp = Join-Path $env:TEMP "finger-mouse-download"
New-Item -ItemType Directory -Force $tmp, $dir | Out-Null
Invoke-WebRequest https://github.com/jimytao/finger-mouse/archive/refs/heads/main.zip -OutFile "$tmp\main.zip" -UseBasicParsing
Expand-Archive "$tmp\main.zip" $tmp -Force
Copy-Item "$tmp\finger-mouse-main\*" $dir -Recurse -Force
Remove-Item $tmp -Recurse -Force
```

If the folder is not empty because Finger Mouse is already there, ask whether to update it. To update, run the same commands without the `throw` line. The person's `settings.json` and `data` folder are kept.

## Step 5: Install

`FROM_START` stops `setup.bat` from waiting for a key press. This takes one to five minutes.

```powershell
Set-Location $dir
$env:FROM_START = "1"
cmd /c ".\setup.bat"
$LASTEXITCODE                             # must be 0
```

## Step 6: Test it

This opens the camera for five seconds without showing a window or controlling anything.

```powershell
& "$dir\.venv\Scripts\python.exe" "$dir\preview.py" --headless --seconds 5 --lang en
```

Success looks like `Exited: time limit reached. 30 fps ...`. About 20 fps or more is good. Log lines from MediaPipe or TensorFlow are normal.

## Step 7: Desktop shortcut, if wanted

```powershell
$desktop = [Environment]::GetFolderPath('Desktop')
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$desktop\Finger Mouse.lnk")
$link.TargetPath = "$dir\.venv\Scripts\pythonw.exe"   # no command window
$link.Arguments = "preview.py --control"
$link.WorkingDirectory = $dir
$link.Save()
```

## Step 8: Hand over

Tell the person, in a few lines:

- **Start:** double-click the shortcut, or `control.bat` in the folder. The tiny window appears after a few seconds. There is no other window; problems are shown in a message box. To practise without controlling anything, open `start.bat`.
- **First gestures:** an open palm starts tracking and the tiny window flashes green, a fist stops it, and pinching thumb and index finger and dragging scrolls. The full table is in [README.md](README.md).
- **The tiny window in the corner:** click pauses, right-click quits, drag moves it, the wheel resizes it.
- **Language:** it follows Windows. To fix it, put `"lang": "en"` or `"lang": "zh"` in `settings.json` in the folder, for example `{"lang": "zh"}`.
- **Remove it:** delete the folder and the shortcut. If you installed `uv` for this, `winget uninstall --id astral-sh.uv` removes it.

## If something goes wrong

| What you see | What to do |
|---|---|
| `Can't open the camera` | Close other programs that use it. Ask the person to open Settings → Privacy & security → Camera and allow desktop apps |
| `The camera picture is black` | Another program is using the camera, often a second Finger Mouse or a meeting. Close it. Also check the lens cover |
| The wrong camera opens | Add `--camera 1` (or `2`) after `control.bat` |
| Below 15 fps | Turn on more light, since webcams slow down in the dark, and close heavy programs |
| `uv` is not found after installing | Open a new PowerShell window |
| Installing packages fails | Check the network or proxy, then run step 5 again. It is safe to repeat |
| Gestures do nothing | The hand must be fully in the picture. Show an open palm first; the small window turns green |
| Gestures do nothing in one program | Windows blocks input to programs that run as administrator. Use a normal program |

## If you are asked to change the code

- `gestures.py` turns hand joints into gestures. `control.py` turns gestures into mouse and key events, and for some gestures asks `context.py` what kind of window is in front (map, slide show, video). `media.py` skips tracks in the app that is playing. `overlay.py` is the tiny window. `preview.py` is the main program and the recorder.
- Settings are at the top of `control.py` (speeds) and `gestures.py` (recognition). Change speeds first; the recognition values were measured from recordings.
- Interface text goes through `T("中文", "English")` in `lang.py`. Keep both languages.
- Run the tests with `.venv\Scripts\python.exe -m unittest`. They take about a minute and need no camera.
- `data/` holds recordings of the person's hands and `settings.json` holds their own settings. Never commit or upload either one.
