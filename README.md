# SeisManta

<img src="./SeisManta_Logo.jpeg" alt="SeisManta" width="260"/>

SeisManta: treatment, interpretation (intercept times, plus-minus) and tomography of multishot
refraction seismic data, for teaching and field work. Tested on Windows 11; it also runs on Linux.

What you can do with SeisManta:

- **Picking**: manual picking trace by trace (the active trace is red and only the left /
  right arrows change it), automatic picking of every shot in one go with "to validate"
  marks, progress of the picking per shot, t0 corrections from the picks.
- **Layered medium**: intercept times and plus-minus (time terms) interpretation, in their
  own windows.
- **Tomography** (pyGIMLi): one window with the data, the inversion progress (chi², RMS,
  RRMS and mean misfit at every iteration) and the model (final model faded by the ray
  coverage, ray coverage, starting model, velocity colour scales to import and export).
- **Teaching levels**: menu entries coloured by level (Licence 3, Master 1, Master 2).

SeisManta is based on **PyRefra** by Hermann Zeyen (Université Paris-Saclay),
<https://github.com/HZeyen/PyRefra> (see [Credits](#credits)).

## Install

1. **Create a folder for the software**, ideally on your server home space
   (e.g. `ad.u-ga.fr/Documents/XXXX/softwares`).
2. **Open Git Bash in that folder**: right-click in the folder and choose **Git Bash Here**.
   The very first time only, let Git Bash use conda: open *Miniforge Prompt* (or
   *Anaconda Prompt*), type `conda init bash`, close it, then open Git Bash.
3. **Download SeisManta** (copy the lines one by one into Git Bash):

```bash
git clone --depth 1 https://gitlab.com/pbo_gitlab/teaching/seismology/seismanta.git
cd seismanta
```

   `--depth 1` downloads only the latest version, without the history of the project: the
   download is smaller and faster. `git pull` still works to update. (Drop `--depth 1` if you
   want the full history, e.g. to contribute.)

4. **Create the conda environment.** A conda environment is a separate Python installation
   with exactly the packages SeisManta needs, so it does not interfere with your other software.
   It is called `seismanta_env`. There are two ways to create it; choose one. Both give the same
   software, and step 5 is the same.

   **Option A: fast install (about 5 minutes, Windows 64 bit only).** The file
   [environment_win64_explicit.txt](./environment_win64_explicit.txt) lists the exact packages
   (218, pyGIMLi included) of an environment known to work. conda has nothing to solve (the slow
   part): it only downloads and installs them. Recommended in the classroom. In Git Bash, in the
   `seismanta` folder:

```bash
conda create -n seismanta_env --file environment_win64_explicit.txt
```

   **Option B: reliable install (about 20 minutes, any system).** The file
   [environment.yml](./environment.yml) only gives loose constraints (Python 3.11, numpy, PyQt5,
   obspy, pgcore...). conda solves them and picks versions compatible with your computer, so it
   also works on macOS and Linux, and on Windows when option A fails (for example a package of
   the exact list is no longer available). Versions may differ slightly from the tested ones.
   In Git Bash, in the `seismanta` folder:

```bash
conda env create -f environment.yml
conda install -n seismanta_env -c gimli -c conda-forge --no-deps "pygimli>=1.5.4,<1.6"
```

   The second line adds pyGIMLi (tomography) without its dependencies: its 3D-viewing
   dependencies (pyvista, VTK, GTK) break the install on Windows and are not needed here
   (details at the top of `environment.yml`).

   Whatever the option, check that the environment exists: `conda env list` must show
   `seismanta_env`. Install on a local disk, not on a network home folder (`conda info` shows
   where environments are created; or use `conda create -p D:\seismanta_env ...`).

5. **Install SeisManta in the environment** (this creates the `seismanta` command):

```bash
conda activate seismanta_env
pip install -e . --no-deps
```

*Maintainer note:* the fast-install file is made on Windows 64 bit, from an up-to-date
environment, with `conda list -n seismanta_env --explicit > environment_win64_explicit.txt`.
Make it again when `environment.yml` changes.

**Environment problems.** If `environment.yml` changed after a `git pull`, update the
environment with `conda env update -n seismanta_env -f environment.yml`. To start again from
scratch, remove it with `conda env remove -n seismanta_env`, then repeat steps 4 and 5 (use
option B if option A failed).

A mouse with a middle button (or wheel) is strongly recommended. On a touchpad, set a
three-finger tap as the middle button (Windows: Settings > Bluetooth & devices > Touchpad).

## Run

```bash
conda activate seismanta_env
cd my_data_folder          # the folder with your SEG2 / SEGY files
seismanta
```

Always run it in the activated environment: on Windows, calling
`envs\seismanta_env\python.exe` directly loads the wrong DLLs and matplotlib crashes.

To test the program, use the example data in [example_data/](./example_data):
`fontaines_salees` (31 shots, 60 geophones, see its [README](./example_data/fontaines_salees/README.md))
and `harma`.

## Update

In Git Bash, in the `seismanta` folder:

```bash
git pull
```

## Documentation

- [2_Data_preparation.md](./2_Data_preparation.md): file naming conventions and geometry files
  of your own data set.
- [SeisManta user manual](./doc/manual/seismanta_manuel.pdf) (in French; LaTeX source in
  [doc/manual](./doc/manual), build with `latexmk -xelatex seismanta_manuel.tex`): every menu and
  function, step by step, on the `harma` example.

## Tests

```bash
conda activate seismanta_env
python -m pytest
```

Run the tests from the `seismanta` folder.

## Credits

Author of SeisManta: **Pierre Bottelin**, Polytech Grenoble, Grenoble-INP, UGA, and ISTerre
(Institut des Sciences de la Terre).

When using SeisManta, please cite it (permanent DOI, all versions):

> Bottelin, P. (2026). SeisManta: refraction seismic data treatment, interpretation and tomography for teaching. Zenodo. https://doi.org/10.5281/zenodo.25380914

SeisManta is based on **PyRefra** by **Hermann Zeyen** (Université Paris-Saclay),
doi 10.5281/zenodo.10728120 (all versions). Please also cite:

> Zeyen, H. and Léger, E. (2024). PyRefra - Refraction seismic data treatment and inversion.
> *Computers & Geosciences*, 185, 105556. doi:10.1016/j.cageo.2024.105556

The tomography is computed with [pyGIMLi](https://www.pygimli.org). Please also cite:

> Rücker, C., Günther, T., Wagner, F.M. (2017). pyGIMLi: An open-source library for modelling
> and inversion in geophysics. *Computers & Geosciences*, 109, 106-123.
> doi:10.1016/j.cageo.2017.07.011

The institution and pyGIMLi logos in `seismanta/resources` are the property of their owners
(see `seismanta/resources/NOTICE.md`).

## License

SeisManta, like PyRefra, is free software, distributed under the GNU General Public License,
version 3 or later (see [LICENSE.txt](LICENSE.txt)), WITHOUT ANY WARRANTY.
