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
# Fallback fonts of the tree cards, used if Vazirmatn cannot be loaded
FONT_FALLBACK = ["Segoe UI"]


def _with_alpha(color: str, opacity: float) -> str:
    """Return `color` ('#RRGGBB') as an ARGB hex string with the given opacity.

    Used for colors that are a see-through version of another token, so changing the
    base color changes them too.
    """
    return f"#{round(opacity * 255):02X}{color.lstrip('#')}"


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
COLOR_PRIMARY_SOFT = _with_alpha(COLOR_PRIMARY, 0.45)  # border of the row buttons
COLOR_COUNT_CHIP_BG = "#EEF6F6"  # every count chip (lists, plan panels)
COLOR_COUNT_CHIP_TEXT = "#0B5A60"  # text of that chip

# Sidebar and top bar
COLOR_SIDEBAR_BG = "#1B2430"
COLOR_SIDEBAR_TEXT = "#C9D1DC"
COLOR_HOVER_LINE = "#2B3645"  # divider under the brand in the sidebar
COLOR_SIDEBAR_LABEL = "#9AA5B4"  # group labels and the brand subtitle
COLOR_SIDEBAR_ACCENT = "#4FB6B6"  # bar on the active sidebar item
COLOR_SIDEBAR_ACTIVE_BG = _with_alpha(COLOR_ON_DARK, 0.10)  # active item: 10% white

# Status colors
COLOR_DONE = "#1E6B45"
COLOR_ACTIVE = "#1450A8"
COLOR_ACTIVE_BG = "#E6EEFA"  # light blue behind the active-jobs count
COLOR_LOCKED = "#6E6E76"  # accent (dot, bar) of a locked step
COLOR_LOCKED_BG = "#ECEAE5"

# Feedback
COLOR_ERROR = "#B3261E"
COLOR_ERROR_BG = "#FBE9E7"
COLOR_SUCCESS_BG = "#E3F1E9"
COLOR_SUCCESS_TEXT = "#0F4A2E"
COLOR_WARNING_TEXT = "#8A4B00"  # a warning that does not block saving

# Process tree cards and connectors (tree_view.py)
COLOR_TREE_TEXT = "#2B2B33"
COLOR_TREE_TEXT_MUTED = "#6F6F78"
COLOR_TREE_CHIP_BG = "#F1F0EA"  # step-number chip on a card
COLOR_TREE_SCRAP = "#C2610A"  # scrap quantity above zero
COLOR_TREE_PLAN_BAR = "#C9C4BA"  # neutral bar of a card without a status
COLOR_TREE_CONNECTOR = "#5A5A64"
COLOR_TREE_SHADOW = "#17000000"  # card shadow: about 9% black (ARGB)

# Type scale
FS_PAGE_TITLE = 25
FS_SECTION_TITLE = 20
FS_PANEL_TITLE = 15
FS_BODY = 14
FS_LABEL = 13
FS_SMALL = 12
FS_BADGE = 11
FS_JOB_TITLE = 17  # part name in the job summary of the operator form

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
SIDEBAR_ACCOUNT_GAP = 6  # extra room between the user's name and logout

# Login page: a two-part card on a grid background
LOGIN_FORM_WIDTH = 390
LOGIN_PANEL_WIDTH = 330
LOGIN_CARD_HEIGHT = 520  # tall enough for the error boxes
LOGIN_CARD_RADIUS = 16
LOGIN_PADDING = 32
LOGIN_BUTTON_HEIGHT = 48
LOGIN_LOGO_SIZE = 72
LOGIN_GRID_STEP = 40
FS_LOGIN_TITLE = 26
FS_LOGIN_BRAND = 28
COLOR_LOGIN_GRID = "#E3DFD7"
COLOR_LOGIN_SHADOW = "#24000000"  # about 14% black (ARGB)
PAGE_HEADING_SPACE = 8  # extra room above and below a page heading
SIDEBAR_ITEM_HEIGHT = 44
SIDEBAR_ITEM_RADIUS = 10
INFO_ICON_SIZE = 15  # info icon of the note boxes (info_note)
DIALOG_WIDTH = 520  # total width of a popup dialog
DIALOG_RADIUS = 13  # popup dialogs, same as cards
DIALOG_FIELD_RADIUS = 9  # fields and buttons inside a popup dialog
DIALOG_ICON_BOX = 44  # round icon badge in a popup title
DIALOG_PADDING = 28  # inner padding of a popup dialog
DIALOG_PRIMARY_PADDING = 36  # left and right padding of the main dialog button
DIALOG_CANCEL_BORDER = 1  # border width of the cancel button in a popup
DIALOG_NOTE_PADDING_V = 14  # top and bottom padding of the note in the delete popup
DIALOG_FOOTER_PADDING_V = 16  # top and bottom padding of the popup footer (buttons)
DIALOG_COMPACT_BOTTOM = (
    20  # space under the body of the delete popup (usual: DIALOG_PADDING)
)

# Shared small sizes
CHIP_RADIUS = 12  # count chips and tinted labels
CHIP_PADDING_H = 10
CHIP_PADDING_V = 3
SMALL_RADIUS = 6  # error boxes, part-code chip, step chip of a tree card
ICON_SIZE = 18  # usual icon size (buttons, date field, empty-state tile)
ICON_SIZE_SMALL = 16  # icon inside a table row button
FIELD_PADDING_H = 12  # left and right padding inside a field-like box
SEARCH_BOX_WIDTH = 320  # search box above every list
TABLE_ROW_HEIGHT_COMPACT = 52  # rows of the step detail table (usual: 60)
TOAST_DURATION_MS = 3500  # how long a toast stays on screen

# Operator form
DRAWING_BUTTON_PADDING = 28  # left and right padding of the drawing button
STATION_BOX_WIDTH = 370  # station dropdown
STATION_BOX_PAD_V = 9  # top and bottom padding inside it (lower = shorter field)
STATION_LABEL_GAP = 6  # gap between the station label and the dropdown

# Order page
QUANTITY_BOX_WIDTH = 410  # quantity box, narrower than the part dropdown
PREVIEW_TREE_INDENT = 24  # indent per level in the text tree of the part preview
PLUS_ICON_SIZE = 30  # plus icon in the intro box

# Process tree (ui/tree_view.py); card size and gaps are build_tree_view defaults
TREE_NODE_WIDTH = 240
TREE_NODE_HEIGHT = 150
TREE_H_GAP = 32
TREE_V_GAP = 64
TREE_CANVAS_PADDING = 24  # space around the whole tree
TREE_CARD_RADIUS = 8
TREE_CARD_PADDING = 12
TREE_CARD_ROW_SPACING = 4
TREE_CARD_SHADOW_BLUR = 6
TREE_ACCENT_WIDTH = 4  # status bar on the edge of a card
TREE_CHIP_PADDING_H = 10  # step-number chip of a card
TREE_CHIP_PADDING_V = 5
TREE_CONNECTOR_WIDTH = 2
TREE_FS_CHIP = 10
TREE_FS_BADGE = 10
TREE_FS_WORKSTATION = 15
TREE_FS_DESCRIPTION = 12
TREE_FS_DETAIL = 10.5

ACCOUNT_CARD_PADDING = 16  # account card of the operator form
STATION_CHIP_RADIUS = 18  # selectable workstation chip in that card
STATION_CHIP_PADDING_H = 14
STATION_CHIP_PADDING_V = 7
SWITCH_SCALE = 0.8  # the default switch is too tall for a card header

TOP_BAR_HEIGHT = 68  # shown instead of the sidebar when there is one page
TOP_BAR_DIVIDER_HEIGHT = 32  # between the user's name and the logout button
EMPTY_CIRCLE_SIZE = 88  # icon circle of the "no workstation" card
EMPTY_ICON_SIZE = 40

# The three step statuses, defined once for every badge and tree card
STATUS_LABELS = {"done": "انجام‌شده", "active": "فعال", "locked": "قفل‌شده"}
# accent: dot and bar color
STATUS_COLORS = {
    "done": COLOR_DONE,
    "active": COLOR_ACTIVE,
    "locked": COLOR_LOCKED,
}
# (background, text) of the soft badge
STATUS_BADGE_COLORS = {
    "done": (COLOR_SUCCESS_BG, COLOR_DONE),
    "active": (COLOR_ACTIVE_BG, COLOR_ACTIVE),
    "locked": (COLOR_LOCKED_BG, COLOR_TEXT_MUTED),
}
