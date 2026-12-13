# Microsoft Store (signed Windows app)

The Microsoft Store certifies and signs MSIX packages for free, so Windows users get a signed PlumbStudio without a paid code-signing certificate. The **Release** workflow builds an unsigned `.msix` from the same PyInstaller folder as the zip and uploads it as the workflow artifact `plumbstudio-msix`. It is not a release asset, because an unsigned MSIX cannot be installed.

One-time setup:

1. Create a free individual developer account in [Partner Center](https://partner.microsoft.com/dashboard) and reserve the app name **PlumbStudio**.
2. In Partner Center, open the app's **Product identity** page and copy `Package/Identity/Name`, `Package/Identity/Publisher` and `Package/Properties/PublisherDisplayName`.
3. In the GitHub repository, **Settings → Secrets and variables → Actions → Variables**, set `MSIX_IDENTITY_NAME`, `MSIX_PUBLISHER` and `MSIX_PUBLISHER_DISPLAY_NAME` to those three values. Without them the package uses the placeholders `Plumbnote.PlumbStudio`, `CN=Plumbnote` and `Plumbnote`, which the Store rejects.

Each release:

1. After the **Release** run for the tag succeeds, download its `plumbstudio-msix` artifact and unzip it.
2. In Partner Center, create a submission, upload `PlumbStudio-v<version>-x64.msix` under **Packages**, fill in the listing and submit it for certification.

To build it locally: `.\packaging\build.ps1 -Clean`, then `python packaging/build_msix.py` (needs Pillow and the Windows SDK's `makeappx.exe`). The package is written to `release-msix\`.
