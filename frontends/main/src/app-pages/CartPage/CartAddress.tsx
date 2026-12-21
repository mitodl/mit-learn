import React, { useEffect, useId, useRef, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { LoadingSpinner, Skeleton, styled } from "ol-components"
import { Alert, Button } from "@mitodl/smoot-design"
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
import type { ComplianceField } from "@/page-components/ComplianceForm/complianceFields"
import ErrorMessageWithSupport from "@/components/ErrorMessageWithSupport/ErrorMessageWithSupport"
import { CartCard, CartCardHeading } from "./CartCard"

/**
 * - `summary`: the saved name and address, with Edit.
 * - `edit`: the form, opened by Edit, with Cancel and Save.
 * - `complete`: the form with no buttons of its own. The payment section's
 *   button submits it, which saves and starts checkout. For a profile that
 *   isn't complete, or one checkout sent back with fields to fix. It stays open
 *   while checkout runs, so fields checkout sends back are highlighted in
 *   place.
 * - `declined`: checkout's export compliance check declined the learner
 *   (CS_700); editing can't help.
 */
type AddressView = "summary" | "edit" | "complete" | "declined"

type FormStatus = { dirty: boolean; busy: boolean }
const CLOSED_FORM: FormStatus = { dirty: false, busy: false }

type CartAddressState = {
  /** Null until the profile has loaded. */
  view: AddressView | null
  /**
   * Fields checkout sent back: empty except in the `complete` form it reopened.
   */
  rejectedFields: ComplianceField[]
  /** Edit should take focus when the summary mounts. */
  focusEdit: boolean
  /** The form's `id`, for the submit button outside it. */
  formId: string
  /** The open form has changes that aren't saved. */
  formDirty: boolean
  /** The open form is saving. */
  formBusy: boolean
  /** The open form reports its status here. */
  reportForm: (status: FormStatus) => void
  edit: () => void
  showSummary: (opts: { focusEdit: boolean }) => void
  /** Opens the form with no Cancel, highlighting `fields`. */
  reopen: (fields: ComplianceField[]) => void
  decline: () => void
  /**
   * Checkout answered without sending the learner back to the form: a `complete`
   * form, which saved before checkout started, shows as the summary.
   */
  settle: () => void
}

/**
 * The address section's state, held by the page so the payment section can
 * submit or wait for the open form, and send the learner back to the form.
 */
const useCartAddress = (): CartAddressState => {
  const user = useQuery(mitxUserQueries.me())
  const [view, setView] = useState<AddressView | null>(null)
  const [rejectedFields, setRejectedFields] = useState<ComplianceField[]>([])
  const [focusEdit, setFocusEdit] = useState(false)
  const formId = useId()
  const [formStatus, setFormStatus] = useState(CLOSED_FORM)
  // The profile picks only the first view. A `complete` form's save refetches
  // it, complete, while checkout can still send the learner back to the form:
  // following it then would swap the form for the summary first. `settle`
  // closes it once checkout has answered.
  if (view === null && user.data) {
    setView(needsComplianceInfo(user.data) ? "complete" : "summary")
  }

  return {
    view,
    rejectedFields,
    focusEdit,
    formId,
    formDirty: formStatus.dirty,
    formBusy: formStatus.busy,
    reportForm: setFormStatus,
    edit: () => setView("edit"),
    showSummary: (opts) => {
      setFocusEdit(opts.focusEdit)
      setView("summary")
    },
    reopen: (fields) => {
      setRejectedFields(fields)
      setView("complete")
    },
    decline: () => {
      setRejectedFields([])
      setView("declined")
    },
    settle: () => {
      setFocusEdit(false)
      setRejectedFields([])
      setView((current) => (current === "complete" ? "summary" : current))
    },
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
 * Why the form is open when checkout sent it back. When nothing is highlighted
 * no field takes focus, so the notice does, on each refusal. A repeat refusal
 * keeps the form mounted and may name the same fields, so the effect follows
 * `rejected`'s identity: each refusal passes a new array.
 */
const RejectionNotice: React.FC<{
  rejected: ComplianceField[]
  onlyHiddenField: boolean
}> = ({ rejected, onlyHiddenField }) => {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (onlyHiddenField) ref.current?.focus()
  }, [rejected, onlyHiddenField])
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
  busy: boolean
  onContinue: () => void
}> = ({ address, busy, onContinue }) => {
  const editing = address.view === "edit"
  const queryClient = useQueryClient()
  const form = useComplianceForm({
    rejectedFields: address.rejectedFields,
    onSaved: () => {
      // The basket's tax follows the learner's country.
      queryClient.invalidateQueries({
        queryKey: basketQueries.current().queryKey,
      })
      if (editing) address.showSummary({ focusEdit: true })
      else onContinue()
    },
    sentrySource: "cart",
  })
  const { focusFirstField } = form
  useEffect(() => {
    if (editing) focusFirstField()
    // Only when Edit opens the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  const { reportForm } = address
  const { dirty } = form.formik
  useEffect(() => {
    reportForm({ dirty, busy: form.busy })
    return () => reportForm(CLOSED_FORM)
  }, [reportForm, dirty, form.busy])

  const handleCancel = () => address.showSummary({ focusEdit: true })
  const spinner = form.busy ? (
    <LoadingSpinner color="inherit" loading={true} size={16} />
  ) : undefined

  return (
    <Form id={address.formId} noValidate onSubmit={form.handleSubmit}>
      {form.rejected.length > 0 ? (
        <RejectionNotice
          rejected={form.rejected}
          onlyHiddenField={form.onlyHiddenFieldRejected}
        />
      ) : null}
      <ComplianceFormFields form={form} />
      {editing ? (
        <Actions>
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
            disabled={form.busy || busy}
            endIcon={spinner}
          >
            Save
          </Button>
        </Actions>
      ) : null}
    </Form>
  )
}

const CardHeader = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const IntroText = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.darkGray2,
  margin: 0,
}))

const WhyButton = styled.button(({ theme }) => ({
  ...theme.typography.body2,
  color: theme.custom.colors.red,
  background: "none",
  border: "none",
  padding: 0,
  cursor: "pointer",
  textDecoration: "underline",
}))

/** Why the cart asks for a legal name and address, behind "Why?". */
const AddressIntro: React.FC = () => {
  const [open, setOpen] = useState(false)
  const whyId = useId()
  return (
    <>
      <IntroText>
        Required to enroll.{" "}
        <WhyButton
          type="button"
          aria-expanded={open}
          aria-controls={whyId}
          onClick={() => setOpen((wasOpen) => !wasOpen)}
        >
          Why?
        </WhyButton>
      </IntroText>
      <IntroText id={whyId} hidden={!open}>
        U.S. export regulations require MIT to check who enrolls, using your
        legal name and address.
      </IntroText>
    </>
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
 * is complete, otherwise the compliance form.
 */
const CartAddress: React.FC<{
  address: CartAddressState
  /** Checkout, or a discount code, is in flight: Edit and Save wait for it. */
  busy: boolean
  /** Called once the `complete` form has saved. */
  onContinue: () => void
}> = ({ address, busy, onContinue }) => {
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
          <AddressForm address={address} busy={busy} onContinue={onContinue} />
        )
    }
  }
  return (
    <CartCard aria-labelledby={headingId}>
      <CardHeader>
        <CartCardHeading id={headingId}>Name and address</CartCardHeading>
        {/* A decline is final, so there is nothing left to explain. */}
        {address.view === "declined" ? null : <AddressIntro />}
      </CardHeader>
      {content()}
    </CartCard>
  )
}

export default CartAddress
export { useCartAddress }
export type { CartAddressState }
