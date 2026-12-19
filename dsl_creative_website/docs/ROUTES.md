# Route Inventory - dsl_creative_website

## Public website

| Route | Purpose |
|---|---|
| `/` | Creative International homepage; replaces Odoo Website default homepage |
| `/about` | About Creative International |
| `/how-it-works` | Student hall lifecycle from application to checkout |
| `/accommodation` | Accommodation, allocation, renewal, transfer and checkout |
| `/accommodation/facilities` | Rooms, common areas and facilities |
| `/fees-payments` | Approved fees/payment process information |
| `/dining` | Dining and food service information |
| `/maintenance` | Maintenance/service-request process |
| `/utilities` | Utilities and Smart Hall information |
| `/security` | Safety, security, visitor and access information |
| `/student-life` | Student life, notices, amenities and community |
| `/policies` | Hall rules, policies, grievance and governance |
| `/notices` | Published public hall notices |
| `/notices/<notice_id>` | Published public notice detail |
| `/support` | Help and support |
| `/complaints` | Complaint/grievance process information |
| `/emergency` | Immediate human emergency route information |
| `/faq` | Student-hall FAQ |
| `/contact` | Contact/enquiry form |
| `/contact/submit` | Contact/enquiry POST endpoint |
| `/search?q=...` | Public website search |
| `/privacy` | Privacy notice placeholder / governed content route |
| `/terms` | Terms placeholder / governed content route |
| `/accessibility` | Accessibility commitment and issue route |

## Authentication and destination routing

| Route | Behavior |
|---|---|
| `/web/login` | Creative International styled Odoo 18 sign-in page |
| `/web` | Destination for authenticated **internal** users after normal sign-in |
| `/my` | Destination for authenticated **portal/external** users after normal sign-in |

If Odoo supplies an explicit `redirect` for a protected destination, the controller respects that destination so the user can continue the requested flow after authentication.

## Authenticated resident portal

| Route | Purpose |
|---|---|
| `/my/hall/allocation/new` | Authenticated hall allocation application (GET and POST) |
| `/my/creative-hall` | Creative International resident dashboard |
| `/my/creative-hall/service/new` | Create a resident hall service request |
| `/my/creative-hall/complaint/new` | Create a confidential complaint/grievance |
| `/my/creative-hall/notices/<notice_id>` | View authorized public/resident notice inside the portal |

## Backend

Internal Hall Officers/Managers receive the **Creative Hall** app menu with Applications, Service Requests, Complaints, Enquiries and Notices.
