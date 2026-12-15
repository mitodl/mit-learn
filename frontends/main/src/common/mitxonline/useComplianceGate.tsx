import React from "react"
import NiceModal from "@ebay/nice-modal-react"
import { useQueryClient } from "@tanstack/react-query"
import type {
  MutateOptions,
  MutationFunctionContext,
  UseMutationResult,
} from "@tanstack/react-query"
import { mitxUserQueries } from "api/mitxonline-hooks/user"
import { checkEnrollmentEligibility } from "api/mitxonline-hooks/enrollment"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import { JustInTimeDialog } from "@/page-components/EnrollmentDialogs/JustInTimeDialog"
import {
  editableComplianceFields,
  needsComplianceInfo,
  rejectedComplianceFields,
} from "@/page-components/ComplianceForm/complianceFields"
import type { ComplianceField } from "@/page-components/ComplianceForm/complianceFields"

/**
 * Holds the single in-flight gated action for the whole tree: the compliance
 * check, and for `mutateWithCompliance`/`ensureEligibility` everything after
 * it up to the recovery dialog closing.
 *
 * It has to be shared rather than per-hook: a product page has two gate
 * instances (the free-enrollment gate, plus the one inside
 * `useReplaceBasketItem`) and the dashboard has one per card. `NiceModal.show`
 * returns the *same* promise when the dialog is already open, so without
 * sharing, each instance awaits one dialog and each resumes its own mutation
 * from a single submit.
 *
 * A provider rather than module-level state, so the ref cannot outlive the
 * tree. A dialog left unresolved (e.g. a test that opens it and never closes
 * it) leaves the promise pending forever; module state would pin that
 * indefinitely and silently make every later enroll click a no-op.
 */
const ComplianceGateContext =
  React.createContext<React.MutableRefObject<Promise<unknown> | null> | null>(
    null,
  )

const ComplianceGateProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const inFlight = React.useRef<Promise<unknown> | null>(null)
  return (
    <ComplianceGateContext.Provider value={inFlight}>
      {children}
    </ComplianceGateContext.Provider>
  )
}

/** `exclusive`'s result when another action's recovery dialog is open. */
const DIALOG_BUSY = Symbol("dialog busy")

/**
 * Gate for actions MITx Online rejects without a complete profile — enrolling
 * and adding a product to the basket both require the export-compliance (OFAC)
 * fields, and MIT separately requires a year of birth.
 *
 * `ensureCompliance()` resolves `true` when the action may proceed, either
 * because nothing was missing or because the user just filled it in. It
 * resolves `false` when they dismissed the dialog, in which case the caller
 * should abandon the action **silently** — a cancel is not an error, so callers
 * must not surface a failure message for it.
 *
 * Paid and checkout paths are gated centrally inside `useReplaceBasketItem`.
 *
 * The profile can also be complete yet still unusable: CyberSource refuses
 * some values (e.g. a last name of "."), and MITx Online then rejects the
 * enrollment naming the fields to fix. Enrollments therefore go through
 * `mutateWithCompliance`, which gates them and recovers from that rejection by
 * opening the dialog on those fields and retrying from it as they correct them.
 */
const useComplianceGate = () => {
  const queryClient = useQueryClient()
  // Collapses concurrent callers (e.g. two dashboard cards clicked before the
  // dialog appears) onto a single check, so a second click can't slip through
  // and start its own mutation while the first is still awaiting the profile
  // fetch or dialog. Falls back to a per-instance ref when no
  // ComplianceGateProvider is mounted, so a gate still works in isolation --
  // it just can't collapse calls from sibling instances.
  const shared = React.useContext(ComplianceGateContext)
  const local = React.useRef<Promise<unknown> | null>(null)
  const inFlight = shared ?? local

  /**
   * Runs `flow` as the tree's only gated step, resolving `cancelled` without
   * running it if another is in flight. Guards the compliance check, so a
   * second caller (e.g. a double-clicked enroll button) doesn't also resume
   * once the first resolves and fire its own enroll/basket mutation, and the
   * recovery dialog -- one per tree, whose `retry` a second `NiceModal.show`
   * would replace -- so it only ever retries the action that opened it. The
   * enrollment request itself runs outside it, so other actions aren't held
   * up while it's in flight.
   */
  const exclusive = React.useCallback(
    <T,>(flow: () => Promise<T>, cancelled: T): Promise<T> => {
      if (inFlight.current) return Promise.resolve(cancelled)
      const promise = flow().finally(() => {
        inFlight.current = null
      })
      inFlight.current = promise
      return promise
    },
    [inFlight],
  )

  const checkCompliance = React.useCallback(async (): Promise<boolean> => {
    // Defaults to "missing" so a failed check fails closed: with no
    // definitive answer, treat it the same as compliance info being
    // missing rather than letting the action through unchecked.
    let missing = true
    try {
      // Fetched on demand rather than subscribed to, so merely rendering an
      // enroll button costs no request, and the compliance state backing the
      // decision is read at the moment the user acts on it -- staleTime: 0
      // overrides the query client's default so a cached profile from
      // minutes ago can't stand in for a live check.
      const user = await queryClient.fetchQuery({
        ...mitxUserQueries.me(),
        staleTime: 0,
      })
      missing = needsComplianceInfo(user)
    } catch {
      // Swallow the fetch error -- `missing` already defaults to `true`,
      // which routes into the dialog below. The dialog fetches the profile
      // itself and lets the user submit fresh values regardless of why
      // this pre-check failed, so it doubles as the retry surface: a
      // transient failure here just means the dialog opens with blank
      // fields instead of prefilled ones, and a real backend outage
      // surfaces as the dialog's own save-error alert.
    }
    if (!missing) return true
    return (await NiceModal.show(JustInTimeDialog)) === true
  }, [queryClient])

  const ensureCompliance = React.useCallback(
    (): Promise<boolean> => exclusive(checkCompliance, false),
    [exclusive, checkCompliance],
  )

  /**
   * `mutation.mutate(variables, options)`, gated by `ensureCompliance`.
   *
   * If MITx Online rejects it on profile fields the dialog can fix (see
   * `rejectedComplianceFields`), the dialog opens on those fields, and each
   * submit saves the profile and retries the mutation while it stays open -
   * every attempt is another real check - until one isn't rejected.
   *
   * While the dialog handles a rejection the mutation is reset, so an inline
   * error alert driven by it doesn't show behind the dialog, and `options`'
   * `onError` doesn't run. The global error toast skips these rejections too
   * (see `handleMutationError`), so a dismissed dialog shows no error.
   * Unlike a cancel before the request, it still runs `onSettled`, since
   * callers use it for what happens whatever the outcome.
   *
   * Attempts settle on `mutateAsync`'s promise rather than on `options`'
   * callbacks, which TanStack Query skips once the calling component
   * unmounts: the dialog lives at the root, so it can outlast its caller
   * (e.g. after browser Back), and its retry must still finish.
   *
   * If another action's recovery dialog is already open, this one waits for
   * it to close and then retries: the profile the learner just fixed usually
   * lets it through, and if it's still rejected its own dialog opens.
   */
  const mutateWithCompliance = React.useCallback(
    async <TData, TError, TVariables, TContext>(
      mutation: Pick<
        UseMutationResult<TData, TError, TVariables, TContext>,
        "mutateAsync" | "reset"
      >,
      variables: TVariables,
      options: MutateOptions<TData, TError, TVariables, TContext> = {},
    ): Promise<void> => {
      if (!(await ensureCompliance())) return

      // Settles with the fields the attempt was rejected on, or [] for any
      // other outcome, which `options` has then handled as usual.
      let lastRejection: {
        error: TError | null
        onMutateResult?: TContext
        context: MutationFunctionContext
      } = { error: null, context: { client: queryClient, meta: undefined } }
      const attempt = async (): Promise<ComplianceField[]> => {
        try {
          await mutation.mutateAsync(variables, {
            ...options,
            onError: (error, ...rest) => {
              if (rejectedComplianceFields(error).length > 0) return
              options.onError?.(error, ...rest)
            },
            onSettled: (data, error, vars, onMutateResult, context) => {
              if (rejectedComplianceFields(error).length > 0) {
                lastRejection = { error, onMutateResult, context }
                mutation.reset()
              } else {
                options.onSettled?.(data, error, vars, onMutateResult, context)
              }
            },
          })
          return []
        } catch (error) {
          // Any other failure has been handled by `options.onError`.
          return rejectedComplianceFields(error)
        }
      }

      let rejectedFields = await attempt()
      if (rejectedFields.length === 0) return
      let saved = await exclusive<unknown>(
        () =>
          NiceModal.show(JustInTimeDialog, { rejectedFields, retry: attempt }),
        DIALOG_BUSY,
      )
      while (saved === DIALOG_BUSY) {
        // Another action's dialog is open: wait for it, then try again.
        await inFlight.current?.catch(() => undefined)
        rejectedFields = await attempt()
        if (rejectedFields.length === 0) return
        saved = await exclusive<unknown>(
          () =>
            NiceModal.show(JustInTimeDialog, {
              rejectedFields,
              retry: attempt,
            }),
          DIALOG_BUSY,
        )
      }
      if (saved === true) return
      options.onSettled?.(
        undefined,
        lastRejection.error,
        variables,
        lastRejection.onMutateResult,
        lastRejection.context,
      )
    },
    [exclusive, ensureCompliance, inFlight, queryClient],
  )

  /**
   * `ensureCompliance`, then the real export compliance check for `target`
   * (the enrollment eligibility endpoint), so a purchase is caught here the
   * way a free enrollment is: if CyberSource rejects profile fields, the
   * dialog opens on them, and each submit re-checks while it stays open.
   *
   * Resolves `true` to continue to the cart, `false` if the learner backed
   * out. A check that can't answer (e.g. throttled) also continues: checkout
   * runs the same check and sends the learner back to fix anything it rejects.
   */
  const ensureEligibility = React.useCallback(
    (target: EnrollmentTarget): Promise<boolean> =>
      exclusive(async () => {
        if (!(await checkCompliance())) return false

        // The fields to fix, or [] when there's nothing the dialog can fix.
        const check = async (): Promise<ComplianceField[]> => {
          try {
            const eligibility = await checkEnrollmentEligibility(target)
            return eligibility.reason_code === "CS_701"
              ? editableComplianceFields(eligibility.missing_fields ?? [])
              : []
          } catch {
            return []
          }
        }

        const rejectedFields = await check()
        if (rejectedFields.length === 0) return true
        return (
          (await NiceModal.show(JustInTimeDialog, {
            rejectedFields,
            retry: check,
          })) === true
        )
      }, false),
    [exclusive, checkCompliance],
  )

  return { ensureCompliance, ensureEligibility, mutateWithCompliance }
}

export { useComplianceGate, ComplianceGateProvider }
