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

1. Apply `database/schema_corrected.sql` to RDS.
2. Add the reference rows the importer expects but the schema does not seed:
   ```sql
   INSERT INTO sources (name, base_url) VALUES
     ('List.am','https://www.list.am'), ('Kvartal.am','https://kvartal.am'), ('WSE.am','https://wse.am')
   ON CONFLICT (name) DO NOTHING;
   INSERT INTO currencies (currency_code, name, symbol) VALUES ('RUB','Russian Ruble','₽')
   ON CONFLICT (currency_code) DO NOTHING;
   ```
3. Import with the **fixed** `cleaning/import_to_db.py` (this branch). The previous version stored `area_sqm = NULL` for all List.am rows (97% of the data) because they have no `area_unit`. If RDS was filled with the old script, clear the listing tables and import again:
   ```sql
   TRUNCATE listings, properties, locations RESTART IDENTITY CASCADE;
   ```
   Check afterwards: `SELECT count(*), count(area_sqm) FROM properties;` should give two equal numbers (14,949).
   `import_to_db.py` connects to `127.0.0.1:5432`; to reach RDS, run it from an EC2 instance through an SSH/SSM port forward, or set the host in the script for that run.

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
