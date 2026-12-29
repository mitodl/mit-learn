import React from "react"
import ErrorPageTemplate from "@/components/ErrorPageTemplate/ErrorPageTemplate"

/** Shown when a user comes back from logging in and still isn't signed in. */
const LoginFailedPage: React.FC = () => (
  <ErrorPageTemplate title="We couldn't log you in. Please try again later." />
)

export default LoginFailedPage
