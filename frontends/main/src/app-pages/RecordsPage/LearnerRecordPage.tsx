"use client"

import React, { useState } from "react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import {
  Container,
  FormDialog,
  DialogActions,
  SimpleSelect,
  Typography,
  styled,
} from "ol-components"
import { Button, TextField } from "@mitodl/smoot-design"
import {
  recordsQueries,
  useRevokeLearnerRecordShare,
  useShareLearnerRecord,
} from "api/mitxonline-hooks/records"
import { RecordView } from "./RecordView"

const Page = styled(Container)({ padding: "40px 0" })

const Header = styled.div({
  display: "flex",
  alignItems: "center",
  justifyContent: "space-between",
  gap: "16px",
  marginBottom: "24px",
})

const Buttons = styled.div({ display: "flex", gap: "12px" })

const Note = styled(Typography)({ marginTop: "16px" })

const Body = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const LearnerRecordPage: React.FC<{ programId: number }> = ({ programId }) => {
  const { data } = useQuery(recordsQueries.learnerRecord(programId))
  const share = useShareLearnerRecord()
  const revoke = useRevokeLearnerRecordShare()
  const [shareOpen, setShareOpen] = useState(false)
  const [sendOpen, setSendOpen] = useState(false)
  const [schoolId, setSchoolId] = useState("")

  if (!data) return <Page />

  const anonymousShare = data.sharing.find(
    (s) => s.is_active && !s.partner_school,
  )
  const link = anonymousShare
    ? `${window.location.origin}/records/shared/${anonymousShare.share_uuid}`
    : ""
  const title = `${data.program.title} - Program Record`

  return (
    <Page>
      <Header>
        <Typography variant="h3" component="h1">
          {title}
        </Typography>
        <Buttons>
          <Button variant="secondary" onClick={() => setSendOpen(true)}>
            Send Program Record
          </Button>
          <Button variant="primary" onClick={() => setShareOpen(true)}>
            Share
          </Button>
        </Buttons>
      </Header>
      <RecordView record={data} />
      <Note variant="body3">
        Note: The name displayed on your Program Record is based on your{" "}
        <Link href="/dashboard/profile">Profile</Link> information.
      </Note>

      <FormDialog
        open={shareOpen}
        onClose={() => setShareOpen(false)}
        onSubmit={(e) => e.preventDefault()}
        title="Allow Sharing?"
        fullWidth
        actions={
          <DialogActions>
            <Button variant="secondary" onClick={() => setShareOpen(false)}>
              Close
            </Button>
          </DialogActions>
        }
      >
        <Body>
          <Button
            variant="secondary"
            disabled={share.isPending || revoke.isPending}
            onClick={() =>
              anonymousShare
                ? revoke.mutate({ programId })
                : share.mutate({ programId })
            }
          >
            {anonymousShare
              ? "Sharing is on. Turn off"
              : "Sharing is off. Turn on"}
          </Button>
          <TextField
            name="share-link"
            label="Link"
            value={link}
            disabled={!anonymousShare}
            InputProps={{ readOnly: true }}
          />
          <Button
            variant="primary"
            disabled={!anonymousShare}
            onClick={() => navigator.clipboard.writeText(link)}
          >
            Copy Link
          </Button>
        </Body>
      </FormDialog>

      <FormDialog
        open={sendOpen}
        onClose={() => setSendOpen(false)}
        title={`Partner School Sharing for ${data.program.title}`}
        fullWidth
        onSubmit={(e) => {
          e.preventDefault()
          share.mutate(
            { programId, partnerSchoolId: Number(schoolId) },
            { onSuccess: () => setSendOpen(false) },
          )
        }}
        actions={
          <DialogActions>
            <Button variant="secondary" onClick={() => setSendOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              disabled={!schoolId || share.isPending}
            >
              Send Record
            </Button>
          </DialogActions>
        }
      >
        <Body>
          <Typography variant="body2">
            You can share your record with partner schools that accept MIT
            credit. A record cannot be unsent.
          </Typography>
          <SimpleSelect
            name="partner-school"
            inputProps={{ "aria-label": "Select School" }}
            renderValue={(v) =>
              data.partner_schools.find((s) => String(s.id) === v)?.name ??
              "Select School"
            }
            value={schoolId}
            onChange={(e) => setSchoolId(String(e.target.value))}
            options={data.partner_schools.map((s) => ({
              value: String(s.id),
              label: s.name,
            }))}
          />
        </Body>
      </FormDialog>
    </Page>
  )
}

export { LearnerRecordPage }
