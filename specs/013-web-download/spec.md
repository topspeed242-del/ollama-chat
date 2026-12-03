# Feature Specification: Download files from the web

**Feature Directory**: `specs/013-web-download`

**Created**: 2026-12-03

**Status**: Implemented

**Input**: User description: "add built in tools to download from the web"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Download a file with one click (Priority: P1)

The owner asks "download the latest release of X" or "save this PDF". The assistant finds the address and asks
to download it. A card shows the exact address, the file name and the folder it will be saved in (the work
folder's `Downloads`), with a warning when it is a program or an archive. **Allow** downloads it; **Don't allow**
does nothing. The file is saved, never opened or run, and Windows marks it as coming from the internet.

**Independent Test**: Ask for a small public PDF; the card shows its address; Allow saves it in `Downloads`.

**Acceptance Scenarios**:

1. **Given** web and saving are on, **When** the assistant wants a file, **Then** nothing is fetched until the
   owner clicks Allow on a card with the exact address, name and folder.
2. **Given** Allow, **Then** the file is saved under a free name (never replacing a file), with the
   internet mark, and the step says where and how big it is.
3. **Given** Don't allow, Stop, 10 minutes passing or a second click, **Then** nothing is fetched or saved.
4. **Given** a program or archive (.exe, .msi, .zip, ...), **Then** the card warns before the click.

### Edge Cases

- Addresses on this PC or the local network are refused, also after redirects (the web rules).
- Over 2 GB, or an error from the site: stopped, the partial file deleted.
- Stop while downloading: stopped, partial file deleted.
- Web or saving switched off before the click: refused.

## Requirements *(mandatory)*

- **FR-001**: Tool `download_file(url, name?)`, offered only when both web and saving are on.
- **FR-002**: Every download needs the owner's click on that exact address (one click, one download, 10 minutes).
- **FR-003**: Saved only in `<work folder or chat folder>\Downloads`, never replacing a file; 2 GB limit.
- **FR-004**: Never opened or run; marked with Windows' internet zone (Zone.Identifier, ZoneId=3).
- **FR-005**: Public internet addresses only, every redirect checked.

## Success Criteria *(mandatory)*

- **SC-001**: A real download from the running app with the real model lands in `Downloads` after one click.
- **SC-002**: Zero bytes fetched without a click (automated test).
