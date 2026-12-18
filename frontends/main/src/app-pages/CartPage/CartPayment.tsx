import React, { useId } from "react"
import { LoadingSpinner, styled } from "ol-components"
import { Button } from "@mitodl/smoot-design"
import type { CartAddressState } from "./CartAddress"
import type { CartCheckout } from "./useCartCheckout"

const PaymentActions = styled.div({
  display: "flex",
  flexDirection: "column",
})

/** Spaced by margin, not gap, so an empty status region takes no room. */
const PaymentNote = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: "8px 0 0",
  "&:empty": { marginTop: 0 },
}))

/**
 * "Continue to payment", or "Complete enrollment" when nothing is due. With the
 * address form open on a profile to complete, it submits that form, which
 * saves, checks and then starts checkout. With Edit's form open it closes the
 * form and checks out with the saved address, unless the form has changes to
 * save first. It waits while checkout or the form's save is in flight, or while
 * `disabled` (e.g. a discount code is being applied).
 */
const CartPayment: React.FC<{
  checkout: CartCheckout
  address: CartAddressState
  disabled: boolean
  /** The order costs something; a free one never reaches the payment page. */
  paymentDue: boolean
}> = ({ checkout, address, disabled, paymentDue }) => {
  const noteId = useId()
  const stripeNoteId = useId()
  const submitsForm = address.view === "complete"
  const unsaved = address.view === "edit" && address.formDirty
  const working = checkout.pending || address.formBusy
  const label = paymentDue ? "Continue to payment" : "Complete enrollment"
  return (
    <PaymentActions>
      <Button
        variant="primary"
        size="large"
        {...(submitsForm
          ? { type: "submit", form: address.formId }
          : {
              onClick: () => {
                // Edits typed while checkout runs would be dropped unsaved.
                if (address.view === "edit") {
                  address.showSummary({ focusEdit: false })
                }
                checkout.start()
              },
            })}
        disabled={working || disabled || unsaved}
        aria-describedby={
          [unsaved && noteId, paymentDue && stripeNoteId]
            .filter(Boolean)
            .join(" ") || undefined
        }
        endIcon={
          working ? (
            <LoadingSpinner color="inherit" loading={true} size={16} />
          ) : undefined
        }
      >
        {label}
      </Button>
      {/* Mounted empty, so the note is announced when it appears. */}
      <PaymentNote id={noteId} role="status">
        {unsaved
          ? paymentDue
            ? "Save your address to continue to payment."
            : "Save your address to complete enrollment."
          : null}
      </PaymentNote>
      {paymentDue ? (
        <PaymentNote id={stripeNoteId}>
          You'll enter your payment details on Stripe's secure checkout page.
        </PaymentNote>
      ) : null}
    </PaymentActions>
  )
}

export default CartPayment
