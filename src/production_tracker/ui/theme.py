"""Design tokens (colors, sizes, fonts) for the whole UI.

How it works: every other UI file imports its look from here, so changing a
color, a font size or the font family is a one-line edit in this file only.
"""

# Bundled Vazirmatn (files live in <project root>/assets/fonts). Flet registers every
# font file under its own family name, so the bold file is a separate family.
FONT_FAMILY = "Vazirmatn"
FONT_FAMILY_BOLD = "Vazirmatn Bold"
FONT_FILES = {
    FONT_FAMILY: "fonts/Vazirmatn-Regular.ttf",
    FONT_FAMILY_BOLD: "fonts/Vazirmatn-Bold.ttf",
}

# Surfaces and borders
COLOR_APP_BG = "#F4F2EE"
COLOR_CARD = "#FFFFFF"
COLOR_CARD_BORDER = "#D8D4CC"
COLOR_FIELD_BORDER = "#6B7480"
COLOR_ROW_LINE = "#E3DFD7"
COLOR_TABLE_HEAD = "#F1EEE8"  # header row of data tables only
COLOR_TAB_TRACK = "#EAE7E0"  # tab track and small icon tiles
COLOR_SOFT_BG = "#F7F5F1"  # light boxes inside a white card (job summary, scrap)
COLOR_INTRO_BG = "#F0F5F4"  # soft teal box above the order form

# Text
COLOR_TEXT = "#1B2430"
COLOR_TEXT_MUTED = "#4A5361"
COLOR_ON_DARK = "#FFFFFF"

# Brand
COLOR_PRIMARY = "#0F6E6E"
COLOR_PRIMARY_DARK = "#0B5757"
COLOR_SELECTED_BG = "#EEF6F6"

# Sidebar and top bar
COLOR_SIDEBAR_BG = "#1B2430"
COLOR_SIDEBAR_TEXT = "#C9D1DC"
COLOR_HOVER_LINE = "#2B3645"  # divider under the brand in the sidebar
COLOR_SIDEBAR_LABEL = "#9AA5B4"  # group labels and the brand subtitle
COLOR_SIDEBAR_ACCENT = "#4FB6B6"  # bar on the active sidebar item
COLOR_SIDEBAR_ACTIVE_BG = "#1AFFFFFF"  # active item: 10% white (ARGB)

# Status colors
COLOR_DONE = "#1E6B45"
COLOR_ACTIVE = "#1450A8"
COLOR_ACTIVE_BG = "#E6EEFA"  # light blue behind the active-jobs count
COLOR_LOCKED_BG = "#ECEAE5"

# Feedback
COLOR_ERROR = "#B3261E"
COLOR_ERROR_BG = "#FBE9E7"
COLOR_SUCCESS_BG = "#E3F1E9"
COLOR_SUCCESS_TEXT = "#0F4A2E"

# Type scale
FS_PAGE_TITLE = 25
FS_SECTION_TITLE = 20
FS_PANEL_TITLE = 15
FS_BODY = 14
FS_LABEL = 13
FS_SMALL = 12
FS_BADGE = 11

# Sizes
FIELD_HEIGHT = 44
BUTTON_HEIGHT = 42
BUTTON_SMALL_HEIGHT = 34  # action button inside a table row
BUTTON_LARGE_HEIGHT = 48  # main submit button of the operator form
TABLE_HEAD_HEIGHT = 44
TABLE_ROW_HEIGHT = 60
CARD_RADIUS = 13
TABLE_RADIUS = 10  # tables, tab pills and note boxes inside a card
FIELD_RADIUS = 7
SIDEBAR_WIDTH = 240
SIDEBAR_ITEM_HEIGHT = 44
SIDEBAR_ITEM_RADIUS = 10
DIALOG_WIDTH = 460
DIALOG_RADIUS = 24  # popup dialogs (add plan step)
DIALOG_FIELD_RADIUS = 14  # fields and buttons inside a popup dialog
DIALOG_ICON_BOX = 44  # round icon badge in a popup title

# Persian labels of the three step statuses
STATUS_LABELS = {"done": "انجام‌شده", "active": "فعال", "locked": "قفل‌شده"}
