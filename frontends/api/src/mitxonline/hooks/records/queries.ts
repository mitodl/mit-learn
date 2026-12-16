import { queryOptions } from "@tanstack/react-query"
import type { V1LearnerRecord } from "@mitodl/mitxonline-api-axios/v1"
import { recordsApi } from "../../clients"

const recordsKeys = {
  root: ["mitxonline", "records"],
  learnerRecord: (programId: number) => [
    ...recordsKeys.root,
    "program",
    programId,
  ],
  sharedLearnerRecord: (uuid: string) => [...recordsKeys.root, "shared", uuid],
}

const recordsQueries = {
  /** The signed-in learner's record for one program. */
  learnerRecord: (programId: number) =>
    queryOptions({
      queryKey: recordsKeys.learnerRecord(programId),
      queryFn: async (): Promise<V1LearnerRecord> => {
        return recordsApi
          .learnerRecordRetrieveById({ id: programId })
          .then((res) => res.data)
      },
    }),
  /** A shared record, viewable without signing in. */
  sharedLearnerRecord: (uuid: string) =>
    queryOptions({
      queryKey: recordsKeys.sharedLearnerRecord(uuid),
      queryFn: async (): Promise<V1LearnerRecord> => {
        return recordsApi
          .learnerRecordRetrieveByUuid({ uuid })
          .then((res) => res.data)
      },
    }),
}

export { recordsQueries, recordsKeys }
