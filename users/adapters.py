from mitol.scim.adapters import UserAdapter

from authentication.hooks import get_plugin_manager
from profiles.models import Profile


def full_name_from_scim(d):
    """
    Return the full name in a SCIM user dict.

    `fullName` is a non-standard top-level attribute (Keycloak's fullName user
    attribute) and isn't always sent. `name` is the SCIM complex attribute
    (formatted/givenName/familyName), so it can't be used as-is.
    """
    name = d.get("name") or {}
    for full_name in (d.get("fullName"), name.get("formatted")):
        if isinstance(full_name, str) and full_name.strip():
            return full_name.strip()
    parts = (name.get("givenName"), name.get("familyName"))
    return " ".join(
        part.strip() for part in parts if isinstance(part, str) and part.strip()
    )


class LearnUserAdapter(UserAdapter):
    """
    Custom adapter to extend django_scim library.  This is required in order
    to extend the profiles.models.Profile model to work with the
    django_scim library.
    """

    @property
    def display_name(self):
        """
        Return the displayName of the user per the SCIM spec.
        """
        return (
            self.obj.profile.name
            if getattr(self.obj, "profile", None) is not None
            else ""
        )

    def from_dict(self, d):
        """
        Consume a ``dict`` conforming to the SCIM User Schema, updating the
        internal user object with data from the ``dict``.

        Please note, the user object is not saved within this method. To
        persist the changes made by this method, please call ``.save()`` on the
        adapter. Eg::

            scim_user.from_dict(d)
            scim_user.save()
        """
        if d.get("name") is None:
            # SCIM allows an explicit null; the base adapter calls .get() on it
            d = {**d, "name": {}}
        super().from_dict(d)

        self.obj.profile = getattr(self.obj, "profile", Profile())
        self.obj.profile.name = full_name_from_scim(d)
        self.obj.profile.email_optin = d.get("emailOptIn", 1) == 1

    def save(self):
        """
        Save the user object and any related objects, such as the profile.
        """
        newly_created = self.is_new_user
        super().save()
        if newly_created:
            pm = get_plugin_manager()
            hook = pm.hook
            hook.user_created(user=self.obj, user_data={})

    def _save_related(self):
        """
        Save models related to the user
        """
        self.obj.profile.user = self.obj
        self.obj.profile.save()

    def _handle_replace_nested_path(self, nested_path, nested_value):
        """Per-path replacement handling"""
        if nested_path.first_path == ("fullName", None, None):
            self.obj.profile.name = full_name_from_scim(
                {
                    "fullName": nested_value,
                    "name": {
                        "givenName": self.obj.first_name,
                        "familyName": self.obj.last_name,
                    },
                }
            )
        elif nested_path.first_path == ("emailOptIn", None, None):
            self.obj.profile.email_optin = nested_value == 1
        else:
            return super()._handle_replace_nested_path(nested_path, nested_value)

        return True
