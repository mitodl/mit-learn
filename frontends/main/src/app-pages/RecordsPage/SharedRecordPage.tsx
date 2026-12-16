"use client"

import React from "react"
import { useQuery } from "@tanstack/react-query"
import { Container, styled } from "ol-components"
import { recordsQueries } from "api/mitxonline-hooks/records"
import { RecordView } from "./RecordView"

const Page = styled(Container)({ padding: "40px 0" })

const SharedRecordPage: React.FC<{ uuid: string }> = ({ uuid }) => {
  const { data } = useQuery(recordsQueries.sharedLearnerRecord(uuid))
  return <Page>{data ? <RecordView record={data} /> : null}</Page>
}

export { SharedRecordPage }
