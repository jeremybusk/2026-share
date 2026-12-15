Worked for 8s

For your current POC, I wouldn't introduce custom OAuth scopes yet. Your application roles and ACA Easy Auth are sufficient.

Scopes become useful when you want to control what a client application can do on behalf of a signed-in user.

1. Scopes vs. roles vs. groups

Feature	Purpose	Example

Group	Who belongs to a collection of users?	myapp.admin
App role	What is the user authorized to do?	Admin
OAuth scope	What is the client authorized to do on behalf of the user?	api.read
Application permission	What can an application do without a user?	api.read.all


Scopes and roles can coexist in the same delegated access token. 

2. Your current architecture — no custom scopes needed

flowchart TD
    U["foo@bar.com"]
    E["Entra ID"]
    G["myapp.admin → Admin"]

    subgraph ACA["Azure Container App"]
        A["Easy Auth"]
        R["React"]
        F["Flask API"]
        A --> R
        R -->|Session cookie| F
    end

    U --> A
    A <--> E
    G --> E

- One App Registration.
- One Enterprise Application.
- One authentication session.
- Same-origin frontend and backend.
- Flask checks the Admin role.

Standard OpenID Connect scopes are still involved in authentication, but you don't need to define custom API scopes.

3. When I would introduce scopes

Suppose you separate your frontend and backend into independently accessible applications.

flowchart TD
    U["foo@bar.com"]
    E["Microsoft Entra ID"]

    subgraph Clients
        R["React SPA"]
        M["Mobile App"]
        C["CLI"]
    end

    subgraph ACA["Azure Container Apps"]
        F["Flask API"]
        D[("PostgreSQL")]
        F --> D
    end

    U --> R
    R <-->|Request token| E
    M <-->|Request token| E
    C <-->|Request token| E
    R -->|Bearer token| F
    M -->|Bearer token| F
    C -->|Bearer token| F

Now you might want different applications to have different permissions, even when the same user is signed in.

Client application	Granted scopes

React admin portal	api.read, api.write, api.delete
Mobile application	api.read, api.write
Reporting application	api.read
Python CLI	api.read, api.write


Even if foo@bar.com is an administrator, the reporting application should only be able to read data through its granted delegated permissions.

4. Azure App Registration configuration

I would typically create two App Registrations for a separate SPA and API.

App Registration	Purpose

myapp-frontend	React SPA authentication
myapp-api	Flask API resource and authorization


Backend — myapp-api

Navigate to App registrations → myapp-api → Expose an API.

Set the Application ID URI.

api://<backend-client-id>

Add scopes.

Scope	Description

api.read	Read application data
api.write	Create and update application data
api.delete	Delete application data


Then define your app roles under App roles.

App role	Assigned security group

Admin	myapp.admin
Editor	myapp.editor
Reader	myapp.reader


Frontend — myapp-frontend

Navigate to API permissions → Add a permission → My APIs → myapp-api → Delegated permissions.

Select the required scopes and grant consent as appropriate. 

5. Example JWT access token

When foo@bar.com logs into the React application, the API access token could contain the following claims.

{
  "aud": "<backend-client-id>",
  "azp": "<frontend-client-id>",
  "preferred_username": "foo@bar.com",
  "scp": "api.read api.write",
  "roles": [
    "Admin"
  ]
}

Claim	Meaning

aud	Intended API
azp	Client application requesting access
scp	Granted delegated scopes
roles	User's assigned application roles


Notice that the user is an administrator, but the client hasn't been granted api.delete.

6. Flask authorization example

Assuming the access token has already been validated for signature, issuer, audience and expiration, your authorization logic could look like this.

from flask import Flask, g, abort

app = Flask(__name__)


def authorize(scope, allowed_roles):
    claims = g.validated_claims

    scopes = claims.get("scp", "").split()
    roles = claims.get("roles", [])

    if scope not in scopes:
        abort(403)

    if not set(roles).intersection(allowed_roles):
        abort(403)


@app.get("/api/users")
def get_users():
    authorize("api.read", ["Reader", "Editor", "Admin"])
    return {"message": "Read users"}


@app.post("/api/users")
def create_user():
    authorize("api.write", ["Editor", "Admin"])
    return {"message": "Created user"}


@app.delete("/api/users/<int:user_id>")
def delete_user(user_id):
    authorize("api.delete", ["Admin"])
    return {"message": "Deleted user"}

Here, g.validated_claims would be populated by trusted authentication middleware.

Resulting authorization matrix

User role	Client scope	Operation	Result

Admin	api.read	GET	✅ Allowed
Admin	api.read	DELETE	❌ Denied
Admin	api.delete	DELETE	✅ Allowed
Reader	api.delete	DELETE	❌ Denied
Editor	api.write	POST	✅ Allowed
Reader	api.write	POST	❌ Denied


Both authorization conditions must be satisfied.

7. When to use each approach

Architecture	Custom delegated scopes	App roles

React + Flask in one ACA with Easy Auth	No	Yes
Separate React SPA calling Flask with bearer tokens	Yes	Yes
Mobile application calling Flask	Yes	Yes
Third-party application accessing user data	Yes	Yes, if applicable
API exposed through Azure APIM with delegated access	Yes	Yes, if applicable
Scheduled background job using managed identity	No	Application roles
Microservice-to-microservice using client credentials	No	Application roles


My recommendation

For your enterprise applications, I would start with a simple delegated scope when you separate the API from the frontend.

Scope:
    access_as_user

Roles:
    Admin
    Editor
    Reader

Groups:
    myapp.admin
    myapp.editor
    myapp.reader

This keeps business authorization in application roles while allowing you to control which clients can call your API.

I would only introduce granular scopes such as api.read, api.write and api.delete when you actually need different client applications to have different levels of delegated access.
