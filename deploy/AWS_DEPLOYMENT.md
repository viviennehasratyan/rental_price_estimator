# Deploying RentScope on the team's AWS setup

The application fits the Terraform in `feature/terraform-infrastructure`:

```
Users → ALB :80 → target group :8080 → EC2 (private subnets) → web container (nginx :8080)
                                                              └─ /api/* → backend container :8000 → RDS PostgreSQL :5432
```

- **Port**: the `web` container publishes **8080**, the target-group port.
- **Health check**: the target group checks `/` with `200-399`; nginx answers it with the app page. `/api/health` reports database and model status for a deeper manual check.
- Both instances run the same `docker-compose.app.yml` and share one RDS database.

## Gaps to close in the infrastructure (DevOps teammate)

These are not in the Terraform yet; the app needs them.

1. **RDS PostgreSQL**: an instance (for example `db.t3.micro`, PostgreSQL 16 or 17) in the two private subnets, with a security group that allows **TCP 5432 from `project-aws-private-ec2-sg`** only.
2. **A way onto the instances**: they are in private subnets with no key pair or bastion. The simplest option is an IAM instance profile with **`AmazonSSMManagedInstanceCore`**, so you can open a shell with Session Manager (the NAT gateway gives the outbound access it needs).
3. **User data**: `deploy/ec2-user-data.sh` installs Docker, Compose and swap and clones the repo. Add it as `user_data` on both `aws_instance` resources, or run it once by hand through Session Manager.
4. **HTTPS and a free public URL**: the ALB only has an HTTP :80 listener. The quickest free option is a **CloudFront distribution** in front of the ALB, which gives `https://<id>.cloudfront.net` with a valid certificate and no domain purchase:
   - Origin: the ALB DNS name (`alb_dns_name` output), protocol **HTTP only**.
   - Viewer protocol policy: **Redirect HTTP to HTTPS**.
   - Allowed methods: **GET, HEAD, OPTIONS, PUT, POST, PATCH, DELETE** (the estimator uses POST).
   - Cache policy: **CachingDisabled**; origin request policy: **AllViewerExceptHostHeader**.
   If you have a domain instead, use an ACM certificate and a 443 listener on the ALB.

## Database preparation (database teammate)

`database/schema_corrected.sql` is the database the app runs on. It holds the
complete dataset, area included, and nothing should go back to the earlier
schema.

1. **A new database**: apply `database/schema_corrected.sql`. It seeds all five
   sources and the four currencies the dataset uses, so no extra inserts are
   needed.
2. **A database that is already loaded**: do not re-apply the schema, which
   would mean reloading the data. Apply the migration instead - it changes no
   listing, property or location row:
   ```bash
   psql -v ON_ERROR_STOP=1 -h <rds-endpoint> -U <user> -d rental_estimator \
        -f database/migrations/001_price_history_and_rent_limits.sql
   ```
   It removes price observations that merely repeat the one before them (saved
   first to `listing_prices_removed_duplicates`), stops later imports from
   adding such repeats, and bounds stored monthly rent valuations.
3. Import with `cleaning/import_to_db.py`. An earlier version stored
   `area_sqm = NULL` for all List.am rows (97% of the data) because they have
   no `area_unit`. Check with
   `SELECT count(*), count(area_sqm) FROM properties;` - two equal numbers
   (14,949) mean the database is the corrected one. Only if those numbers
   differ was RDS filled by the old script, and only then clear and import
   again:
   ```sql
   TRUNCATE listings, properties, locations RESTART IDENTITY CASCADE;
   ```
   The importer reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and
   `DB_PASSWORD`, so point it at RDS from an EC2 instance, or through an
   SSH/SSM port forward, without editing the script. Running it again on an
   unchanged dataset is a no-op; a later collection with changed rents appends
   those observations.

## On each EC2 instance

```bash
sudo -iu ec2-user
cd /opt/rentscope
git checkout <branch with the app>   # after it is merged, just dev or main
cat > .env <<'ENV'
DB_HOST=<rds-endpoint>.eu-north-1.rds.amazonaws.com
DB_PORT=5432
DB_NAME=rental_estimator
DB_USER=<user>
DB_PASSWORD=<password>
DB_SSLMODE=require
ENV
chmod 600 .env
./deploy/deploy.sh
```

`deploy.sh` pulls, builds both images, starts them and waits for `/api/health`. Run it again to redeploy after a merge.

- Stop: `docker compose -f docker-compose.app.yml down`
- Logs: `docker compose -f docker-compose.app.yml logs -f backend`
- Status: `curl -s localhost:8080/api/health`

## Before the presentation

- Open the public URL on a laptop and a phone: Home, Estimator (run one estimate), Market Explorer (click two districts), Listing Risk, About.
- `curl https://<public-url>/api/health` returns `"status":"ok"`, `"database":true`, `"model_loaded":true`.
- In the target group, both instances show **healthy**.
- Nothing calls an outside service at runtime: fonts, district boundaries and the map are served by the app itself.
- To save costs afterwards: stop the EC2 instances and RDS, and delete the NAT gateway, which is charged by the hour.
