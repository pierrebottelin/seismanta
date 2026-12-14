# SeisManta

<img src="./SeisManta_Logo.jpeg" alt="SeisManta" width="260"/>

SeisManta: treatment, interpretation (intercept times, plus-minus) and tomography of multishot
refraction seismic data, for teaching and field work. Tested on Windows 11; it also runs on Linux.

SeisManta is based on **PyRefra** by Hermann Zeyen (Université Paris-Saclay),
<https://github.com/HZeyen/PyRefra> (see [Credits](#credits)).

## Install

1. **Create a folder for the software**, ideally on your server home space
   (e.g. `ad.u-ga.fr/Documents/XXXX/softwares`).
2. **Open Git Bash in that folder**: right-click in the folder and choose **Git Bash Here**.
   The very first time only, let Git Bash use conda: open *Miniforge Prompt* (or
   *Anaconda Prompt*), type `conda init bash`, close it, then open Git Bash.
3. **Download SeisManta and install it** (copy the lines one by one into Git Bash):

```bash
git clone https://gitlab.com/pbo_gitlab/teaching/seismology/seismanta.git
cd seismanta
conda env create -f environment.yml
conda install -n seismanta_env -c gimli -c conda-forge --no-deps "pygimli>=1.5.4,<1.6"
conda activate seismanta_env
pip install -e . --no-deps
```

Why pyGIMLi is installed with `--no-deps`: its 3D-viewing dependencies (pyvista, VTK, GTK)
break the install on Windows and are not needed here (details in `environment.yml`).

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
- [PyRefra_manual.pdf](./doc/PyRefra_manual.pdf): menu entries and options (PyRefra manual).
- [PyRefra_guide.pdf](./doc/PyRefra_guide.pdf): how to work with the program, step by step.
- [1_Installation.md](./1_Installation.md): the original PyRefra installation guide, for
  reference only (SeisManta is installed as above).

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

The logos in `seismanta/resources` are the property of their owners (see
`seismanta/resources/NOTICE.md`). Thanks to Manuel Zeyen for the PyRefra icon.

## License

SeisManta, like PyRefra, is free software, distributed under the GNU General Public License,
version 3 or later (see [LICENSE.txt](LICENSE.txt)), WITHOUT ANY WARRANTY.
