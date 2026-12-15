import React from "react"
import {
  Typography,
  FormDialog,
  DialogActions,
  Stack,
  LoadingSpinner,
} from "ol-components"
import { Button } from "@mitodl/smoot-design"
import NiceModal, { muiDialogV5 } from "@ebay/nice-modal-react"
import {
  ComplianceFormFields,
  useComplianceForm,
} from "@/page-components/ComplianceForm/ComplianceForm"
import type { ComplianceField } from "@/page-components/ComplianceForm/complianceFields"

type JustInTimeDialogProps = {
  rejectedFields?: ComplianceField[]
  /**
   * Retries the rejected action once the profile is saved, resolving with any
   * fields that are still rejected - the dialog stays open on those, and
   * closes once none are left. Must not reject: report a failed attempt as
   * fields to fix, or as none (closing the dialog) when nothing here can help.
   */
  retry?: () => Promise<ComplianceField[]>
}

/**
 * Collects the profile information MITx Online needs before an enrollment or
 * checkout can proceed, using the shared compliance form (see
 * `useComplianceForm`).
 *
 * Resolves `true` once the profile has been saved and `false` if the user backs
 * out, so callers can continue or abandon the action that triggered it. This
 * dialog only updates the profile — it does not enroll.
 *
 * `rejectedFields` opens it after an enrollment was rejected because the
 * export compliance check couldn't use those fields, and with `retry`,
 * submitting also retries the enrollment.
 */
const JustInTimeDialogInner: React.FC<JustInTimeDialogProps> = ({
  rejectedFields,
  retry,
}) => {
  const modal = NiceModal.useModal()
  const onSaved = () => {
    modal.resolve(true)
    modal.hide()
  }
  const form = useComplianceForm({
    rejectedFields,
    retry:
      retry &&
      (async () => {
        const fields = await retry()
        return fields.length > 0
          ? { kind: "fields", fields }
          : { kind: "eligible" }
      }),
    onSaved,
    // `retry` never reports a decline here.
    onDeclined: onSaved,
  })
  const { busy } = form

  const dialogProps = muiDialogV5(modal)
  const TransitionProps = {
    ...dialogProps.TransitionProps,
    // MUI moves focus into the dialog on entering, so the first rejected
    // field is focused once that has finished.
    onEntered: form.focusFirstRejected,
  }

  const handleClose = () => {
    // A save in flight must run to completion: closing mid-submit would
    // resolve this modal `false` while `onSubmit` could still land and
    // resolve/hide it again, letting a cancelled action's caller and a
    // just-completed save race for the final outcome.
    if (busy) return
    modal.resolve(false)
    modal.hide()
  }

  // Opened for an enrollment CyberSource rejected, rather than for empty fields.
  const openedForRejection = !!rejectedFields?.length
  // With only a hidden field rejected, submitting clears it with the rest of
  // the address.
  const intro = !openedForRejection
    ? "We need a bit more info before you can enroll."
    : form.onlyHiddenFieldRejected
      ? "We couldn't verify your address. Please review it and submit again."
      : "We couldn't verify some of your details. Please check the highlighted fields and try again."

  return (
    <FormDialog
      noValidate
      title="Just a Few More Details"
      fullWidth
      onReset={form.formik.resetForm}
      onSubmit={form.formik.handleSubmit}
      {...dialogProps}
      TransitionProps={TransitionProps}
      onClose={handleClose}
      actions={
        <DialogActions>
          <Button variant="secondary" onClick={handleClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            variant="primary"
            type="submit"
            disabled={busy}
            endIcon={
              busy ? (
                <LoadingSpinner color="inherit" loading={true} size={16} />
              ) : undefined
            }
          >
            Submit
          </Button>
        </DialogActions>
      }
    >
      <Stack direction="column" gap="24px">
        <Typography variant="body1">{intro}</Typography>
        <ComplianceFormFields form={form} />
      </Stack>
    </FormDialog>
  )
}

const JustInTimeDialog = NiceModal.create(JustInTimeDialogInner)

export { JustInTimeDialog }
