# Tag leftover AWS spend

The shared account has one invoice. Cost Explorer groups UnblendedCost by
the activated keys **Organization** and **Project**. The catalog is
[`contracts/aws-billing.json`](../../contracts/aws-billing.json). Values
are case-sensitive. Do not rename the keys; Cost Explorer orphans history
if a key changes.

This page is the console path for leftovers CDK does not tag. Taggable
stack resources already get the pairs below on the next deploy. Tag
Editor changes on those resources are overwritten by that deploy.

November 2026 will not move. Cost Explorer keeps the tags that were on
the resource at the time of the charge. New tags apply from the next
usage day, and can take up to 24 hours to show.

## Values to apply

| Who | `Organization` | `Project` |
| --- | --- | --- |
| Finding Alpha | `LX Software` | `Finding Alpha` |
| Siu Tin Dei | `LX Software` | `Siu Tin Dei` |
| Evolve Sprouts API | `Evolve Sprouts` | `Backend` |
| Evolve Sprouts public site | `Evolve Sprouts` | `Public Website` |
| Evolve Sprouts admin | `Evolve Sprouts` | `Admin Website` |
| Evolve Sprouts training | `Evolve Sprouts` | `Training Website` |
| LX Software public site | `LX Software` | `Public Website` |
| LX Software admin | `LX Software` | `Admin Console` |
| Shared CDK bootstrap | `LX Software` | `CDK Bootstrap` |

Leave `Organization=Personal` alone. That spend is meant to stay
Unallocated. Tax and Support have no resource to tag.

Finding Alpha used `findingalpha` for both keys until 16 November 2026.
Those leftover values are why last month shows Unallocated Finding Alpha.

Search both **ap-southeast-1** and **us-east-1** (CloudFront, ACM, WAF,
and the us-east-1 bootstrap stack).

## 1. Confirm the keys are active

1. Open **Billing and Cost Management**.
2. **Cost allocation tags**.
3. User-defined tags **Organization** and **Project** must be **Active**.
   Do not activate extra keys for this split.

## 2. See what Cost Explorer still groups as leftover

1. Open **Cost Explorer**.
2. Date: this month (going-forward check) and last month (the invoice).
3. Granularity: **Monthly**. Unblended cost.
4. Group by **Tag: Organization**.

You should see `LX Software`, `Evolve Sprouts`, and a leftover group.
That leftover is empty Organization, `findingalpha`, or `Personal`.

5. Group by **Tag: Project** on the same range.

Leftover Project values to fix: `findingalpha`, `(untagged)`, names that
are not in the table above.

6. Optional: filter Tag Organization = `findingalpha`. Every dollar in
   that filter is Finding Alpha that the catalog cannot match.

## 3. Fix the old Finding Alpha slug in Tag Editor

1. Search the console for **Tag Editor**, or open **Resource Groups &
   Tag Editor** → **Tag Editor**.
2. Regions: **ap-southeast-1** and **us-east-1** (or All regions).
3. Resource types: **All supported**.
4. Tags: key `Organization`, value `findingalpha`. Search.
5. Select all results that are Finding Alpha (names start with
   `findingalpha`).
6. **Manage tags of selected resources** → edit `Organization` to
   `LX Software` and `Project` to `Finding Alpha` → save.
7. Repeat the search with key `Project`, value `findingalpha`. Same
   replacement if anything remains.

A later Finding Alpha deploy will set the same pair on taggable stack
resources. Tag Editor is still needed for ACM, log groups, Scheduler,
and bootstrap.

## 4. Find resources with no Organization tag

In Tag Editor, search again with no tag filter, then sort or filter the
results for a missing **Organization** column. Prefer Cost Explorer
(step 2) to see which untagged lines actually cost money, then tag only
those.

Name prefixes:

| Prefix | Tags |
| --- | --- |
| `findingalpha` | `LX Software` / `Finding Alpha` |
| `lxsoftware-siutindei` | `LX Software` / `Siu Tin Dei` |
| `evolvesprouts` | `Evolve Sprouts` / the Project for that stack |
| `lxsoftware` (admin, public www) | `LX Software` / `Admin Console` or `Public Website` |
| `CDKToolkit` | `LX Software` / `CDK Bootstrap` |

Skip IAM policies, API routes, and other free types if Tag Editor cannot
tag them.

## 5. EventBridge Scheduler (Finding Alpha)

CloudFormation cannot tag `AWS::Scheduler::Schedule`. Finding Alpha
bills a 15-minute tick plus five other schedules.

1. Switch to the stack region (**ap-southeast-1**).
2. **Amazon EventBridge** → **Scheduler** → **Schedules**.
3. Open each of:

   - `findingalpha-tick`
   - `findingalpha-ingest-daily`
   - `findingalpha-weekly-refresh`
   - `findingalpha-kb-sync-check`
   - `findingalpha-monthly-rebalance`
   - `findingalpha-monthly-review`

4. **Tags** → add `Organization=LX Software` and
   `Project=Finding Alpha`.

Repeat for any `siutindei` or `evolvesprouts` schedule that has no
Organization tag, using the table in this page.

## 6. ACM certificates (us-east-1)

CloudFront certs are imported by ARN, so they are not in the product
stacks.

1. Region **us-east-1**.
2. **Certificate Manager** → each cert used by Finding Alpha, Siu Tin
   Dei, Evolve Sprouts, or LX Software.
3. **Tags**: the pair from the table for that product.

## 7. CloudWatch log groups

Lambda can create a log group on first invoke without stack tags.

1. **CloudWatch** → **Log groups** in the stack region, then again in
   **us-east-1**.
2. Filter `/aws/lambda/findingalpha` (and the other prefixes above).
3. Open each group → **Tags** → the matching pair.

## 8. CDK bootstrap

1. **CloudFormation** in the stack region and in **us-east-1**.
2. Stack `CDKToolkit` (or the qualifier used in
   `CDK_BOOTSTRAP_QUALIFIER`).
3. **Stack info** → **Tags** → `Organization=LX Software`,
   `Project=CDK Bootstrap`.

That spend then lands in the LX Software catch-all, not Unallocated.

## 9. Bedrock (Finding Alpha)

The knowledge base `findingalpha-theory` already carries
`Project=Finding Alpha` from CDK. Confirm **Organization=LX Software**
on the knowledge base in **Amazon Bedrock** → **Knowledge bases**.

Data sources have no CloudFormation tag property. If the console shows a
Tags tab on a data source, apply the same pair. If it does not, that
ingest/storage line stays untagged.

## 10. Check the result

Wait up to 24 hours, then:

1. Cost Explorer for **today’s month**, group by Tag Organization.
   `findingalpha` should be gone. Untagged should be tax, Support, and
   anything you left as Personal.
2. Admin console **LX Software → Dashboard → AWS** (after the Finding
   Alpha catalog deploy). Finding Alpha is its own row. Unallocated
   should no longer list a `findingalpha` project.

Do not expect last month’s invoice PDF or last month’s Cost Explorer
groups to change.
