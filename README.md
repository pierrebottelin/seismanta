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
git clone https://gitlab.com/pbo_gitlab/teaching/seismology/seismanta.git
cd seismanta
```

4. **Create the conda environment from `environment.yml`.** A conda environment is a separate
   Python installation with exactly the packages SeisManta needs, so it does not interfere with
   your other software. The file [environment.yml](./environment.yml), in the `seismanta` folder,
   lists these packages (Python 3.11, numpy, PyQt5, obspy, pgcore...) and gives the environment
   its name, `seismanta_env`. Still in Git Bash, in the `seismanta` folder:

```bash
conda env create -f environment.yml
```

   This downloads and installs the packages (several minutes). Then add pyGIMLi (tomography)
   without its dependencies: its 3D-viewing dependencies (pyvista, VTK, GTK) break the install
   on Windows and are not needed here (details at the top of `environment.yml`):

```bash
conda install -n seismanta_env -c gimli -c conda-forge --no-deps "pygimli>=1.5.4,<1.6"
```

   Check that the environment exists: `conda env list` must show `seismanta_env`.

5. **Install SeisManta in the environment** (this creates the `seismanta` command):

```bash
conda activate seismanta_env
pip install -e . --no-deps
```

**Fast install (classroom, Windows 64 bit).** The file
[environment_win64_explicit.txt](./environment_win64_explicit.txt) lists the exact packages of a
working environment, so conda has nothing to solve (the slow part of step 4) and only downloads
and installs them. In Git Bash, in the `seismanta` folder, instead of steps 4 and 5:

```bash
conda create -n seismanta_env --file environment_win64_explicit.txt
conda activate seismanta_env
pip install -e . --no-deps
```

Install on a local disk, not on a network home folder (`conda info` shows where environments
are created; or use `conda create -p D:\seismanta_env ...`). The file is made on Windows 64 bit
with `conda list -n seismanta_env --explicit > environment_win64_explicit.txt`; make it again
when `environment.yml` changes.

**Environment problems.** If `environment.yml` changed after a `git pull`, update the
environment with `conda env update -n seismanta_env -f environment.yml`. To start again from
scratch, remove it with `conda env remove -n seismanta_env`, then repeat steps 4 and 5.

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
- The PyRefra documentation, still valid for the menu entries SeisManta inherited (the
  SeisManta windows and menus have changed since):
  [PyRefra_manual.pdf](./doc/PyRefra_manual.pdf) (menu entries and options) and
  [PyRefra_guide.pdf](./doc/PyRefra_guide.pdf) (how to work with the program, step by step).
- [1_Installation.md](./1_Installation.md) and [Linux_Installation.md](./Linux_Installation.md):
  the original PyRefra installation guides, for reference only (SeisManta is installed as
  above).

## Tests

```bash
conda activate seismanta_env
python -m pytest
```

Run the tests from the `seismanta` folder.

## Credits

Author of SeisManta: **Pierre Bottelin**, Polytech Grenoble, Grenoble-INP, UGA, and ISTerre
(Institut des Sciences de la Terre).

SeisManta is based on **PyRefra** by **Hermann Zeyen** (Université Paris-Saclay),
doi 10.5281/zenodo.10728121. When using SeisManta, please cite:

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
