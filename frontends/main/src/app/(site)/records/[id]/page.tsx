import React from "react"
import type { Metadata } from "next"
import type { AppPageProps } from "@/common/searchParams"
import { notFound } from "next/navigation"
import { standardizeMetadata } from "@/common/metadata"
import { LearnerRecordPage } from "@/app-pages/RecordsPage/LearnerRecordPage"

export const metadata: Metadata = standardizeMetadata({
  title: "Program Record",
  robots: { index: false },
})

const Page: React.FC<AppPageProps<"/records/[id]">> = async ({ params }) => {
  const programId = Number((await params).id)
  if (!Number.isInteger(programId)) notFound()
  return <LearnerRecordPage programId={programId} />
}

export default Page
