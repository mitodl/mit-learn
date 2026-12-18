import React from "react"
import { styled, ActionButton } from "@mitodl/smoot-design"
import { Popover } from "ol-components"
import { RiInformation2Line } from "@remixicon/react"
import type { DiscountKind } from "@/common/mitxonline"

const INFO_LABEL = "Applied savings"
/** The `(i)` button's name; the row beside it already reads INFO_LABEL. */
const INFO_BUTTON_LABEL = "About applied savings"

const INFO_BODY: Record<DiscountKind, string | null> = {
  credit:
    "One previous purchase from this program can be credited toward the full program's price.",
  aid: "Based on your approved financial aid.",
  // A sale or a personal code explains itself: the row already names an amount
  // and there is no rule behind it the learner could act on.
  other: null,
}

/**
 * Centers the icon on the label's line box. Works because inline-flex is
 * inline-level, so verticalAlign applies to the container itself.
 */
const InfoButtonContainer = styled.span(({ theme }) => ({
  marginLeft: "8px",
  display: "inline-flex",
  verticalAlign: "middle",
  height: theme.typography.body2.lineHeight,
  alignItems: "center",
  "> button": {
    color: theme.custom.colors.silverGrayDark,
  },
}))

const InfoPopover = styled(Popover)({
  width: "300px",
  maxWidth: "100vw",
})

const InfoBody = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

/**
 * The rule behind the deduction. A popover rather than a dialog: it explains
 * one row, and the price it explains stays on screen beside it.
 *
 * Opening is bound to click, which covers pointer, touch and keyboard alike —
 * hover would leave touch users with nothing to reach it by. Click-away and
 * Escape close it, and focus returns to the icon.
 *
 * It opens upwards because the rows below it are the total this popover exists
 * to explain; the default placement covers them at every width. Popper still
 * flips it down when there is no room above.
 */
const InfoPopoverButton: React.FC<{ body: string }> = ({ body }) => {
  const [anchor, setAnchor] = React.useState<HTMLButtonElement | null>(null)
  return (
    <InfoButtonContainer>
      <ActionButton
        size="small"
        variant="text"
        aria-label={INFO_BUTTON_LABEL}
        aria-haspopup="dialog"
        aria-expanded={!!anchor}
        onClick={(event) => setAnchor(event.currentTarget)}
      >
        <RiInformation2Line aria-hidden="true" />
      </ActionButton>
      <InfoPopover
        aria-label={INFO_LABEL}
        anchorEl={anchor}
        placement="top-end"
        open={!!anchor}
        onClose={() => setAnchor(null)}
      >
        <InfoBody>{body}</InfoBody>
      </InfoPopover>
    </InfoButtonContainer>
  )
}

export { INFO_BODY, INFO_LABEL, InfoPopoverButton }
