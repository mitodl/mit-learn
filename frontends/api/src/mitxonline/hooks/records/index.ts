import { useMutation, useQueryClient } from "@tanstack/react-query"
import type { MutationHookOptions } from "../../../mutations/mutationMeta"
import { recordsApi } from "../../clients"
import { recordsKeys, recordsQueries } from "./queries"

/** Turn on the anonymous share link, or send the record to a partner school. */
const useShareLearnerRecord = ({ meta }: MutationHookOptions = {}) => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (opts: { programId: number; partnerSchoolId?: number }) =>
      recordsApi.learnerRecordShare({
        id: opts.programId,
        V1LearnerRecordShareRequest: { partnerSchool: opts.partnerSchoolId },
      }),
    onSettled: (_data, _error, opts) => {
      queryClient.invalidateQueries({
        queryKey: recordsKeys.learnerRecord(opts.programId),
      })
    },
    meta,
  })
}

/** Turn off the anonymous share link. */
const useRevokeLearnerRecordShare = ({ meta }: MutationHookOptions = {}) => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (opts: { programId: number }) =>
      recordsApi.learnerRecordRevoke({ id: opts.programId }),
    onSettled: (_data, _error, opts) => {
      queryClient.invalidateQueries({
        queryKey: recordsKeys.learnerRecord(opts.programId),
      })
    },
    meta,
  })
}

export {
  recordsQueries,
  recordsKeys,
  useShareLearnerRecord,
  useRevokeLearnerRecordShare,
}
