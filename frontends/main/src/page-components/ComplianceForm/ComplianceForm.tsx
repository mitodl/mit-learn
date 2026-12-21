import React from "react"
import {
  styled,
  Stack,
  SimpleSelectField,
  SimpleSelectOption,
  SelectChangeEvent,
} from "ol-components"
import { Alert, TextField, VisuallyHidden } from "@mitodl/smoot-design"
import { useQuery } from "@tanstack/react-query"
import { useFormik } from "formik"
import type { FormikProps } from "formik"
import * as Sentry from "@sentry/nextjs"
import type { AxiosError } from "axios"
import {
  mitxUserQueries,
  useUpdateUserMutation,
} from "api/mitxonline-hooks/user"
import { SILENCE_ERROR_TOAST } from "api/mutation-meta"
import {
  FIELD_SPECS,
  COMPLIANCE_FIELDS,
  initialComplianceValues,
  isFieldRequired,
  compliancePatchPayload,
  complianceSchema,
  postalCodeLabel,
  requiresSubdivision,
  subdivisionOptions,
  yearOfBirthOptions,
} from "./complianceFields"
import type { ComplianceField, ComplianceFormValues } from "./complianceFields"
import type { ComplianceCheckResult } from "./complianceCheck"

/** Only `retry` can report a decline, so `onDeclined` comes with it. */
type RetryOptions =
  | {
      /**
       * Retries the rejected action once the profile is saved. `fields`
       * highlights the fields still rejected and keeps the form open,
       * `declined` calls `onDeclined`, and `eligible` calls `onSaved`. Must not
       * reject: report a failed attempt as one of those.
       */
      retry?: () => Promise<ComplianceCheckResult>
      /** Called when `retry` reports a decline that editing can't fix (CS_700). */
      onDeclined: () => void
    }
  | { retry?: undefined; onDeclined?: undefined }

type UseComplianceFormOptions = RetryOptions & {
  /**
   * Fields a compliance check rejected. They stay highlighted until a save
   * whose `retry` reports something else, or until a new array is passed.
   * Keep the array stable across renders (e.g. in state): each new one, even
   * if equal, replaces the highlighting.
   */
  rejectedFields?: ComplianceField[]
  /** Called after a save that leaves nothing rejected. */
  onSaved: () => void
  /** Which page the form is on, sent to Sentry as the `source` tag. */
  sentrySource: "jit_dialog" | "cart"
}

type ComplianceFormState = {
  /** Submit through `handleSubmit`, which also moves focus to the first invalid field. */
  formik: Omit<FormikProps<ComplianceFormValues>, "handleSubmit" | "submitForm">
  /** The `<form>`'s `onSubmit`. */
  handleSubmit: (event?: React.FormEvent) => Promise<void>
  /** A save, or the retry after it, is in flight. */
  busy: boolean
  rejected: ComplianceField[]
  /** The last save failed. */
  saveError: boolean
  /**
   * Only fields this country doesn't show (e.g. a stale state) are rejected,
   * so nothing is highlighted.
   */
  onlyHiddenFieldRejected: boolean
  focusFirstField: () => void
  focusFirstRejected: () => void
  /** For `ComplianceFormFields`: the fields it renders, in order. */
  visibleFields: ComplianceField[]
  /** For `ComplianceFormFields`, which attaches it to the fields' container. */
  fieldsRef: React.RefObject<HTMLDivElement | null>
}

/** Introduces a form opened on fields a compliance check rejected. */
const REJECTED_FIELDS_INTRO =
  "We couldn't verify some of your details. Please check the highlighted fields and try again."

const SelectPlaceholder = styled("span")(({ theme }) => ({
  color: theme.custom.colors.silverGrayDark,
}))

const NO_REJECTED_FIELDS: ComplianceField[] = []

const PLACEHOLDER_LABEL = "Please Select"

const placeholderOption: SimpleSelectOption = {
  value: "",
  label: PLACEHOLDER_LABEL,
  disabled: true,
}

/**
 * Focusable control within a field wrapper. A `SimpleSelectField` renders a
 * `role="combobox"` element alongside an `aria-hidden` native input carrying
 * the name, so the hidden input is skipped.
 */
const FOCUSABLE_CONTROL = '[role="combobox"], input:not([aria-hidden="true"])'

/**
 * Dotted path to every leaf of a DRF error body, e.g.
 * `errors.legal_address.country`. Keys only: this form holds a legal name and
 * home address, so the messages and values must not leave the browser.
 */
const errorPaths = (body: unknown, prefix = ""): string[] => {
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return prefix ? [prefix] : []
  }
  return Object.entries(body).flatMap(([key, value]) =>
    errorPaths(value, prefix ? `${prefix}.${key}` : key),
  )
}

/**
 * State for the profile information MITx Online needs before an enrollment or
 * checkout can proceed: the export-compliance (OFAC) fields it reports via
 * `compliance_missing_fields`, plus the year of birth backing MIT's
 * minimum-age requirement. Render it with `ComplianceFormFields`, inside a
 * `<form>` submitting through `handleSubmit`.
 *
 * Every field is prefilled from the existing profile, not just the ones
 * reported missing, so a value that is present but incorrect can be
 * corrected.
 *
 * `rejectedFields` are fields the export compliance check couldn't use (see
 * `rejectedComplianceFields`): they're highlighted so the learner knows what
 * to correct, even though none of them is empty. With `retry`, submitting
 * also retries the rejected action, and a further rejection updates the
 * highlighted fields in place rather than calling `onSaved`.
 */
const useComplianceForm = ({
  rejectedFields = NO_REJECTED_FIELDS,
  retry,
  onSaved,
  onDeclined,
  sentrySource,
}: UseComplianceFormOptions): ComplianceFormState => {
  const user = useQuery(mitxUserQueries.me())
  // Failures are surfaced by the inline error alert in ComplianceFormFields
  // (driven by `updateUser.isError`), so opt out of the global error toast to
  // avoid a double alert. The caught `mutateAsync` rejection does not
  // suppress the cache-level `onError`, so this opt-out is what prevents it.
  const updateUser = useUpdateUserMutation({ meta: SILENCE_ERROR_TOAST })
  const fieldsRef = React.useRef<HTMLDivElement>(null)
  const [rejected, setRejected] = React.useState(rejectedFields)
  // Tracked apart from Formik's isSubmitting: the save refetches the profile,
  // and with enableReinitialize the new initial values reset the form,
  // clearing isSubmitting while the retry is still in flight.
  const [retrying, setRetrying] = React.useState(false)
  // `rejectedFields` can change without a remount (e.g. a modal shown again
  // mid hide transition), so follow it here. Compared by identity, not
  // value: a new show rejected on the same fields must still replace what a
  // retry has highlighted since.
  const [syncedFields, setSyncedFields] = React.useState(rejectedFields)
  if (rejectedFields !== syncedFields) {
    setSyncedFields(rejectedFields)
    setRejected(rejectedFields)
  }

  const formik = useFormik({
    enableReinitialize: true,
    validateOnChange: false,
    validateOnBlur: false,
    initialValues: initialComplianceValues(user.data),
    validationSchema: complianceSchema,
    onSubmit: async (values) => {
      try {
        await updateUser.mutateAsync({
          PatchedUserRequest: compliancePatchPayload(
            values,
            user.data?.user_profile?.year_of_birth,
            { keepPostalCode: rejected.includes("postal_code") },
          ),
        })
      } catch (error) {
        // Return without calling onSaved, so the entered values survive; the
        // error alert is driven by updateUser.isError.
        const status = (error as AxiosError).response?.status
        const context = {
          // Tags, not extra: Sentry indexes these, so one issue can be faceted
          // by status rather than needing a message per case to split them.
          tags: {
            source: sentrySource,
            status: String(status ?? "none"),
            // An unauthenticated GET of users/me answers 200 carrying
            // is_anonymous, so this form can render for users the PATCH
            // rejects.
            mitx_is_anonymous: String(user.data?.is_anonymous ?? "unknown"),
          },
          extra: { paths: errorPaths((error as AxiosError).response?.data) },
        }
        if (status && status < 500) {
          // Capture 4xx here, which this codebase otherwise leaves unreported.
          // `complianceSchema` validated this payload before it went out, so a
          // rejection means something upstream disagrees with us — not a
          // learner typo.
          Sentry.captureMessage("Compliance form: save rejected", {
            level: "warning",
            ...context,
          })
        } else {
          Sentry.captureException(error, context)
        }
        return
      }
      if (retry) {
        setRejected([])
        setRetrying(true)
        const result = await retry().finally(() => setRetrying(false))
        if (result.kind === "fields") {
          setRejected(result.fields)
          return
        }
        if (result.kind === "declined") {
          onDeclined()
          return
        }
      }
      onSaved()
    },
  })

  const focusField = React.useCallback((field: ComplianceField) => {
    const wrapper = fieldsRef.current?.querySelector(
      `[data-compliance-field="${field}"]`,
    )
    wrapper?.querySelector<HTMLElement>(FOCUSABLE_CONTROL)?.focus()
    // Bring the whole field into view, error text included - focusing only
    // scrolls far enough to show the input.
    wrapper?.scrollIntoView?.({ block: "nearest" })
  }, [])

  // Formik's own submit validates too, but reports nothing about which field
  // failed, so validate here first and move focus to the first invalid field.
  const handleSubmit = async (event?: React.FormEvent) => {
    event?.preventDefault()
    const errors = await formik.validateForm()
    const firstInvalid = COMPLIANCE_FIELDS.find((field) => errors[field])
    if (firstInvalid) {
      focusField(firstInvalid)
      return
    }
    await formik.submitForm()
  }

  const showSubdivision = requiresSubdivision(formik.values.country)
  // The postal code is sent for every country, so a postal code CyberSource
  // rejected is shown even where it isn't normally collected.
  const visibleFields = COMPLIANCE_FIELDS.filter(
    (field) =>
      (field !== "state" && field !== "postal_code") ||
      showSubdivision ||
      (field === "postal_code" && rejected.includes("postal_code")),
  )
  // Focus the first rendered field an action was rejected on, and again
  // whenever a retry is rejected.
  const firstRejected = visibleFields.find((field) => rejected.includes(field))
  React.useEffect(() => {
    if (firstRejected) focusField(firstRejected)
  }, [rejected, firstRejected, focusField])

  return {
    formik,
    handleSubmit,
    // isValidating covers handleSubmit's validation, which Formik runs
    // asynchronously before isSubmitting turns on.
    busy: formik.isSubmitting || formik.isValidating || retrying,
    rejected,
    saveError: updateUser.isError,
    onlyHiddenFieldRejected: rejected.length > 0 && !firstRejected,
    focusFirstField: () => focusField(visibleFields[0]),
    focusFirstRejected: () => {
      if (firstRejected) focusField(firstRejected)
    },
    visibleFields,
    fieldsRef,
  }
}

/**
 * The fields of a `useComplianceForm`, with its save-error alert. Renders no
 * `<form>`, buttons or copy: the container owns those.
 */
const ComplianceFormFields: React.FC<{ form: ComplianceFormState }> = ({
  form,
}) => {
  const { formik, rejected, visibleFields, fieldsRef, saveError } = form
  const { errors } = formik
  const countries = useQuery(mitxUserQueries.countries())
  const [subdivisionNotice, setSubdivisionNotice] = React.useState("")

  const selectedCountry = countries.data?.find(
    ({ code }) => code === formik.values.country,
  )

  const handleCountryChange = (event: SelectChangeEvent<string>) => {
    const nextCountry = event.target.value
    formik.setFieldValue("country", nextCountry)
    // A subdivision code (and, similarly, a postal/zip code) is only ever
    // meaningful under the country it was entered for -- e.g. "US-MA" isn't
    // an option in Canada's province list. Clearing both unconditionally,
    // before branching below, avoids a stale value surviving a switch
    // between two countries that both require them (US -> CA), which would
    // otherwise leave the state select holding a value absent from its own
    // options.
    formik.setFieldValue("state", "")
    formik.setFieldValue("postal_code", "")
    const nextName = countries.data?.find(
      ({ code }) => code === nextCountry,
    )?.name
    if (requiresSubdivision(nextCountry)) {
      // State and postal code appear (or become required) as a result of this
      // change, so announce it rather than inserting fields silently.
      setSubdivisionNotice(
        `${FIELD_SPECS.state.label} and ${postalCodeLabel(nextCountry)} are required for ${nextName ?? "this country"}.`,
      )
    } else {
      setSubdivisionNotice("")
    }
  }

  const renderField = (field: ComplianceField) => {
    const spec = FIELD_SPECS[field]

    const name = field
    const value = formik.values[name]
    const label =
      name === "postal_code"
        ? postalCodeLabel(formik.values.country)
        : spec.label
    // A rejected field is flagged while it's in `rejected`; the schema's own
    // errors take precedence.
    const errorText =
      errors[name] ??
      (rejected.includes(name)
        ? `Please enter a valid ${label.toLowerCase()}.`
        : undefined)
    const shared = {
      name,
      label,
      required: isFieldRequired(name, formik.values.country),
      error: !!errorText,
      errorText,
      fullWidth: true,
    }

    if (spec.kind === "text") {
      return (
        <TextField {...shared} value={value} onChange={formik.handleChange} />
      )
    }

    // The remaining kinds are selects. `renderValue` supplies the greyed
    // placeholder that a disabled first option cannot render on its own.
    const options: SimpleSelectOption[] =
      spec.kind === "country"
        ? [
            placeholderOption,
            ...(countries.data?.map(({ code, name: label }) => ({
              value: code,
              label,
            })) ?? []),
          ]
        : spec.kind === "state"
          ? [
              placeholderOption,
              ...subdivisionOptions(selectedCountry).map(
                ({ code, name: label }) => ({ value: code, label }),
              ),
            ]
          : [
              placeholderOption,
              ...yearOfBirthOptions().map((year) => ({
                value: year,
                label: year,
              })),
            ]

    return (
      <SimpleSelectField
        {...shared}
        options={options}
        // Until the countries have loaded, MUI would warn about a value that
        // is not among the options — country's own list is empty, and so is
        // state's (it's derived from the matched country's subdivisions).
        value={
          (spec.kind === "country" || spec.kind === "state") && !countries.data
            ? ""
            : value
        }
        onChange={
          spec.kind === "country" ? handleCountryChange : formik.handleChange
        }
        renderValue={
          value
            ? undefined
            : () => <SelectPlaceholder>{PLACEHOLDER_LABEL}</SelectPlaceholder>
        }
      />
    )
  }

  return (
    <Stack direction="column" gap="24px" ref={fieldsRef}>
      {visibleFields.map((field) => (
        <div key={field} data-compliance-field={field}>
          {renderField(field)}
        </div>
      ))}
      <VisuallyHidden aria-live="polite" aria-atomic="true">
        {subdivisionNotice}
      </VisuallyHidden>
      {saveError && (
        <Alert severity="error">
          There was a problem saving your details. Please try again later.
        </Alert>
      )}
    </Stack>
  )
}

export { useComplianceForm, ComplianceFormFields, REJECTED_FIELDS_INTRO }
export type { UseComplianceFormOptions, ComplianceFormState }
