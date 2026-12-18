import React, { useEffect, useId, useRef, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { LoadingSpinner, Skeleton, styled } from "ol-components"
import { Alert, Button } from "@mitodl/smoot-design"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import { mitxUserQueries } from "api/mitxonline-hooks/user"
import { basketQueries } from "api/mitxonline-hooks/baskets"
import type { Country, User } from "@mitodl/mitxonline-api-axios/v0"
import {
  ComplianceFormFields,
  REJECTED_FIELDS_INTRO,
  useComplianceForm,
} from "@/page-components/ComplianceForm/ComplianceForm"
import {
  needsComplianceInfo,
  subdivisionOptions,
} from "@/page-components/ComplianceForm/complianceFields"
import { checkEnrollmentCompliance } from "@/page-components/ComplianceForm/complianceCheck"
import type { ComplianceField } from "@/page-components/ComplianceForm/complianceFields"
import ErrorMessageWithSupport from "@/components/ErrorMessageWithSupport/ErrorMessageWithSupport"
import { CartCard, CartCardHeading } from "./CartCard"

/**
 * - `summary`: the saved name and address, with Edit.
 * - `edit`: the form, opened by Edit, with Cancel and Save.
 * - `complete`: the form with no Cancel, whose one button saves, checks and
 *   continues to payment: for a profile that isn't complete, or one checkout
 *   or the compliance check sent back with fields to fix.
 * - `declined`: the compliance check declined the learner (CS_700); editing
 *   can't help.
 */
type AddressView = "summary" | "edit" | "complete" | "declined"

type CartAddressState = {
  /** Null until the profile has loaded. */
  view: AddressView | null
  /**
   * The saved address came back eligible on this page, including a check that
   * couldn't answer; Continue doesn't run it again.
   */
  checked: boolean
  rejectedFields: ComplianceField[]
  /** Edit should take focus when the summary mounts. */
  focusEdit: boolean
  edit: () => void
  showSummary: (opts: { checked: boolean; focusEdit: boolean }) => void
  /** Opens the form with no Cancel, highlighting `fields`. */
  reopen: (fields: ComplianceField[]) => void
  decline: () => void
  setChecked: (checked: boolean) => void
}

/**
 * The address section's state, held by the page so the payment section can
 * read whether the address has been checked and send the learner back to the
 * form.
 */
const useCartAddress = (): CartAddressState => {
  const user = useQuery(mitxUserQueries.me())
  const [view, setView] = useState<AddressView | null>(null)
  const [checked, setChecked] = useState(false)
  const [rejectedFields, setRejectedFields] = useState<ComplianceField[]>([])
  const [focusEdit, setFocusEdit] = useState(false)
  // The profile picks only the first view. A save refetches it, complete, while
  // its compliance check is still running: following it then would swap the
  // form for the summary before the check could reject it.
  if (view === null && user.data) {
    setView(needsComplianceInfo(user.data) ? "complete" : "summary")
  }

  return {
    view,
    checked,
    rejectedFields,
    focusEdit,
    edit: () => {
      setRejectedFields([])
      setView("edit")
    },
    showSummary: (opts) => {
      setChecked(opts.checked)
      setFocusEdit(opts.focusEdit)
      setRejectedFields([])
      setView("summary")
    },
    reopen: (fields) => {
      setChecked(false)
      setRejectedFields(fields)
      setView("complete")
    },
    decline: () => setView("declined"),
    setChecked,
  }
}

const AddressLines = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
  whiteSpace: "pre-line",
}))

const SummaryRow = styled.div({
  display: "flex",
  justifyContent: "space-between",
  alignItems: "flex-start",
  gap: "16px",
})

const Form = styled.form({
  display: "flex",
  flexDirection: "column",
  gap: "24px",
})

const Actions = styled.div({
  display: "flex",
  justifyContent: "flex-end",
  gap: "16px",
})

/** Name, then the address one line per line, country last. */
const addressLines = (user: User, countries: Country[] = []): string => {
  const address = user.legal_address
  if (!address) return ""
  const country = countries.find(({ code }) => code === address.country)
  const state = subdivisionOptions(country).find(
    ({ code }) => code === address.state,
  )
  const locality = [
    [address.city, state?.name ?? address.state].filter(Boolean).join(", "),
    address.postal_code,
  ]
    .filter(Boolean)
    .join(" ")
  return [
    [address.first_name, address.last_name].filter(Boolean).join(" "),
    address.street_address_1,
    address.street_address_2,
    locality,
    country?.name ?? address.country,
  ]
    .filter(Boolean)
    .join("\n")
}

const AddressSummary: React.FC<{
  address: CartAddressState
  busy: boolean
}> = ({ address, busy }) => {
  const user = useQuery(mitxUserQueries.me())
  const countries = useQuery(mitxUserQueries.countries())
  const editRef = useRef<HTMLButtonElement>(null)
  const { focusEdit } = address
  useEffect(() => {
    if (focusEdit) editRef.current?.focus()
  }, [focusEdit])
  if (!user.data) return null
  return (
    <SummaryRow>
      <AddressLines>{addressLines(user.data, countries.data)}</AddressLines>
      <Button
        ref={editRef}
        variant="secondary"
        size="small"
        onClick={address.edit}
        disabled={busy}
      >
        Edit
      </Button>
    </SummaryRow>
  )
}

/**
 * Why the form is open when a check sent it back. It takes focus when nothing
 * is highlighted, since no field does then.
 */
const RejectionNotice: React.FC<{ onlyHiddenField: boolean }> = ({
  onlyHiddenField,
}) => {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (onlyHiddenField) ref.current?.focus()
  }, [onlyHiddenField])
  return (
    <div ref={ref} tabIndex={-1}>
      <Alert severity="warning">
        {onlyHiddenField
          ? "We couldn't verify your address. Please review it and try again."
          : REJECTED_FIELDS_INTRO}
      </Alert>
    </div>
  )
}

const AddressForm: React.FC<{
  address: CartAddressState
  target: EnrollmentTarget | null
  busy: boolean
  onContinue: () => void
}> = ({ address, target, busy, onContinue }) => {
  const editing = address.view === "edit"
  const queryClient = useQueryClient()
  const form = useComplianceForm({
    rejectedFields: address.rejectedFields,
    retry: target
      ? () => {
          // The saved address changed, so it is unchecked until this check
          // passes, even if the learner then cancels.
          address.setChecked(false)
          return checkEnrollmentCompliance(target)
        }
      : undefined,
    onSaved: () => {
      // The basket's tax follows the learner's country.
      queryClient.invalidateQueries({
        queryKey: basketQueries.current().queryKey,
      })
      address.showSummary({ checked: true, focusEdit: editing })
      if (!editing) onContinue()
    },
    onDeclined: address.decline,
    sentrySource: "cart",
  })
  const { focusFirstField } = form
  useEffect(() => {
    if (editing) focusFirstField()
    // Only when Edit opens the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleCancel = () =>
    address.showSummary({ checked: address.checked, focusEdit: true })
  const spinner = form.busy ? (
    <LoadingSpinner color="inherit" loading={true} size={16} />
  ) : undefined

  return (
    <Form noValidate onSubmit={form.handleSubmit}>
      {form.rejected.length > 0 ? (
        <RejectionNotice onlyHiddenField={form.onlyHiddenFieldRejected} />
      ) : null}
      <ComplianceFormFields form={form} />
      <Actions>
        {editing ? (
          <>
            <Button
              variant="secondary"
              onClick={handleCancel}
              disabled={form.busy}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              disabled={form.busy}
              endIcon={spinner}
            >
              Save
            </Button>
          </>
        ) : (
          <Button
            variant="primary"
            type="submit"
            disabled={form.busy || busy}
            endIcon={spinner}
          >
            Continue to payment
          </Button>
        )}
      </Actions>
    </Form>
  )
}

/** A final decline. It takes focus, since the button that led here is gone. */
const DeclinedMessage: React.FC = () => {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => ref.current?.focus(), [])
  return (
    <div ref={ref} tabIndex={-1}>
      <Alert severity="error">
        <ErrorMessageWithSupport>
          We can't complete your enrollment. Error code: CS_700.
        </ErrorMessageWithSupport>
      </Alert>
    </div>
  )
}

/**
 * The learner's legal name and address: a summary with Edit once the profile
 * is complete, otherwise the compliance form. Saving runs the export
 * compliance check for `target`, if the item has one.
 */
const CartAddress: React.FC<{
  address: CartAddressState
  target: EnrollmentTarget | null
  /**
   * Checkout, or a discount code, is in flight: Edit and "Continue to payment"
   * wait for it.
   */
  busy: boolean
  /**
   * Called once the `complete` form has saved and its check, if any, came back
   * eligible.
   */
  onContinue: () => void
}> = ({ address, target, busy, onContinue }) => {
  const headingId = useId()
  const user = useQuery(mitxUserQueries.me())
  const content = () => {
    switch (address.view) {
      case null:
        return user.isError ? (
          <Alert severity="error">
            We couldn't load your name and address. Please refresh the page to
            try again.
          </Alert>
        ) : (
          <Skeleton variant="rectangular" height="96px" />
        )
      case "declined":
        return <DeclinedMessage />
      case "summary":
        return <AddressSummary address={address} busy={busy} />
      default:
        return (
          <AddressForm
            address={address}
            target={target}
            busy={busy}
            onContinue={onContinue}
          />
        )
    }
  }
  return (
    <CartCard aria-labelledby={headingId}>
      <CartCardHeading id={headingId}>Name and address</CartCardHeading>
      {content()}
    </CartCard>
  )
}

export default CartAddress
export { useCartAddress }
export type { CartAddressState }
