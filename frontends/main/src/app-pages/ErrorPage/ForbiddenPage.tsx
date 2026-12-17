import React from "react"
import ErrorPageTemplate from "@/components/ErrorPageTemplate/ErrorPageTemplate"
import LoginFailedPage from "@/components/LoginFailedPage/LoginFailedPage"
import { userQueries } from "api/hooks/user"
import { useQuery } from "@tanstack/react-query"
import { useRedirectToAuth } from "@/common/useRedirectToAuth"

const ForbiddenPage: React.FC = () => {
  const user = useQuery({
    ...userQueries.me(),
    staleTime: 0, // Force refetch on mount
  })

  const isAuthenticated = user.isFetchedAfterMount
    ? !!user.data?.is_authenticated
    : undefined
  const loginFailed = useRedirectToAuth({ isAuthenticated })

  if (loginFailed) return <LoginFailedPage />

  return (
    <ErrorPageTemplate
      // Continue to show loading state while redirecting
      loading={!isAuthenticated}
      title="You do not have permission to access this resource."
    />
  )
}

export default ForbiddenPage
