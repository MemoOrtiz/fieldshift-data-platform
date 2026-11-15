# Field Shift — Arquitectura en AWS

Nov 14, 2026 · @Guillermo Daniel Ortiz Aguilar

## Resumen

El MVP vive en AWS en **una sola región, us-west-2 (Oregón)**, con tres servicios principales y casi sin servidores que administrar. Es la misma arquitectura del documento maestro (pipeline offline + API + frontend), traducida a servicios de AWS.

| Pieza | Servicio AWS | Decisión clave |
| --- | --- | --- |
| Frontend (React) | **S3 + CloudFront** | Archivos estáticos; incluye el modo `?demo=1` como respaldo |
| API + motor (FastAPI) | **Lambda con imagen de contenedor + API Gateway HTTP API** | Mismo código FastAPI, sin cambios, con Lambda Web Adapter |
| Datos precalculados | **Dentro de la imagen de la API** (`data/precomputed` en el repo) | Igual que el documento maestro: los datos viven en el repositorio |
| Pipeline ETL | **Laptop de DATA** | Hace commit de `data/precomputed/`; el push redespliega la API |
| Despliegue | **GitHub Actions** con OIDC (sin llaves guardadas) + AWS SAM | Un push a `main` despliega todo; una sola plantilla (`template.yaml`) |

Por qué us-west-2: es la región donde viven NASA Earthdata Cloud y el bucket público de POWER. Si después el pipeline corre en AWS, podrá leer esos datos directo y sin costo de transferencia.

Decisiones tomadas hoy que este documento asume: la demo y la historia van en México; la celda de validación en el sur de Texas queda como **paso posterior** (V1-V2) y no cambia la arquitectura, solo agrega una celda más a los datos.

### ¿Coincide con el documento maestro?

Sí. El documento maestro ya elegía "frontend estático (CloudFront) + API en Lambda con contenedor", "Parquet/JSON versionados en el repositorio" y "CI de GitHub con despliegue automático de `main`"; esto solo lo aterriza en servicios concretos. Una primera versión de este documento sí se salía del alcance y se recortó:

| Se había propuesto | Ahora | Razón |
| --- | --- | --- |
| Bucket `fieldshift-data` con *releases*, `current.json` y workflow `publish-data` | Datos dentro de la imagen; el bucket pasa a "después del hackathon" | El maestro guarda los datos en el repo; un bucket extra es una pieza más que puede fallar |
| Rutas `/api/*` en CloudFront | `/v1/*` y `/health` | Son las rutas exactas del contrato OpenAPI; no hay que reescribir prefijos |
| Lambda arm64 | x86\_64 | Los runners de GitHub Actions son x86: se evita emular otra arquitectura |
| Buckets y CloudFront creados a mano | Todo en `template.yaml` | Menos pasos manuales y se puede recrear en minutos |
| Pipeline en ECS Fargate | Sigue como "después" | Sin cambios: fuera del MVP |

Lo que este documento agrega sin salirse del alcance: rol OIDC para GitHub, alerta de presupuesto y logs con retención de 14 días. Son mínimos de seguridad y costo, no funciones nuevas.

## Vista general

El agricultor solo habla con CloudFront; la NASA solo habla con el ETL. La API nunca consulta servicios externos durante la demo: lee los datos que el ETL dejó en el repositorio y que viajan dentro de su imagen.

&#91;embedded content: arquitectura del MVP en AWS · us-west-2\]

GitHub Actions también sube el build del frontend a S3 web e invalida CloudFront (no dibujado para no cruzar líneas).

## Componentes

### Frontend: S3 + CloudFront

- Bucket S3 **privado** con el build de Vite (`dist/`); CloudFront lo sirve con Origin Access Control (OAC), así el bucket nunca es público.
- Una **CloudFront Function** reescribe las rutas del SPA (`/comparar`, `/mapa`) a `index.html`. No se usan páginas de error personalizadas porque convertirían los 404 de la API en 200.
- El mismo CloudFront reenvía **`/v1/*` y `/health`** a la API, sin caché. Frontend y API comparten dominio, así que **no hace falta CORS** y el frontend llama rutas relativas.
- El JSON del modo `?demo=1` va dentro del build: la demo funciona aunque la API falle.

### API y motor: Lambda + API Gateway HTTP API

- La app FastAPI se empaqueta como **imagen de contenedor** (SAM crea el repositorio ECR solo). Se usa imagen y no zip porque pandas, numpy y pyarrow juntos se acercan al límite de tamaño de un zip de Lambda.
- **Lambda Web Adapter** traduce los eventos de Lambda a HTTP normal, así FastAPI corre con `uvicorn` igual que en la laptop. Es una sola línea en el Dockerfile.
- **API Gateway HTTP API** delante de Lambda, con límite de tasa de 20 solicitudes por segundo y ráfagas de 50.
- Configuración: 2048 MB de memoria, 29 s de timeout, arquitectura x86\_64.
- Los Parquet viajan **dentro de la imagen**; al arrancar (*cold start*), la función los carga a memoria una sola vez.

### Pipeline ETL

- **Durante el hackathon**: corre en la laptop de DATA, que hace commit de `data/precomputed/` (pocos MB). El push a `main` reconstruye la imagen y la API queda con los datos nuevos.
- **Después**: la misma imagen del pipeline corre como tarea de **ECS Fargate** en us-west-2, lanzada por **EventBridge Scheduler**, con las credenciales de Earthdata en **Secrets Manager**, y los datos pasan a un bucket propio.

### Alternativas descartadas

| Opción | Por qué no |
| --- | --- |
| AWS App Runner | AWS lo puso en modo mantenimiento: desde el 30 de abril de 2026 [no acepta clientes nuevos](https://encore.dev/articles/end-of-app-runner) |
| ECS Fargate para la API | Contenedor encendido 24/7 con costo fijo y más piezas (balanceador, red); innecesario con tráfico de demo |
| EC2 | Hay que administrar el servidor, parches y escalamiento |
| Base de datos (RDS, DynamoDB) | Los datos son unos MB de solo lectura; un archivo en memoria es más rápido y no cuesta |
| Amplify Hosting | Válido, pero S3 + CloudFront da más control para servir la API bajo el mismo dominio |

Riesgo conocido de Lambda: el *cold start* con pandas e imagen de contenedor puede tardar varios segundos en la primera llamada. Mitigación: llamar `/health` un minuto antes de la demo para dejarla caliente.

## Datos: dentro de la imagen

Los datos del MVP no usan un bucket propio: van en el repositorio (`data/precomputed/`) y se copian dentro de la imagen de la API, como dice el documento maestro. Son unos MB para 10-20 celdas.

1. DATA corre el ETL y hace commit de `data/precomputed/` (Parquet + `manifest.json`).
2. El push a `main` dispara `deploy-api`: reconstruye la imagen con los datos nuevos y la despliega.
3. Al arrancar, Lambda carga los Parquet a memoria; `/health` muestra la versión del `manifest.json` y si falta alguna tabla.
4. Volver atrás = revertir el commit de datos; GitHub Actions redespliega la versión anterior.

Si falta una tabla, la API sigue respondiendo y la lista en `missing_tables`; el motor desactiva el criterio asociado. Un bucket de datos con versiones solo se justifica cuando el pipeline corra solo en AWS (después del hackathon).

## Despliegue y CI/CD

Todo se despliega desde GitHub Actions al hacer push a `main`. **Una sola plantilla SAM (`template.yaml`)** crea la API, la función, el bucket web, CloudFront y la alerta de presupuesto; nada se crea a mano salvo el rol de GitHub. Los pasos de primera vez están en `docs/DEPLOY.md`.

### Permisos sin llaves

GitHub Actions entra a AWS con **OIDC**: la plantilla `infra/github-oidc.yaml` crea el rol `fieldshift-deploy`, que confía solo en el repositorio del equipo y la rama `main`. No se guarda ninguna llave de AWS en GitHub: solo el ARN del rol como secreto `AWS_DEPLOY_ROLE_ARN`. Permisos: PowerUser más la creación de roles IAM limitada a nombres que empiezan con `fieldshift-` (los que crea SAM para Lambda).

### Workflows

| Workflow | Se dispara con | Pasos |
| --- | --- | --- |
| `ci.yml` | Cada PR y push a `main` | Ruff, pytest, build del frontend (si existe) y build de la imagen |
| `deploy-api.yml` | Push a `main` que toca `backend/`, `data/precomputed/`, `Dockerfile` o `template.yaml` | `sam build` → `sam deploy` → prueba de `/health` |
| `deploy-web.yml` | Push a `main` que toca `frontend/` | `npm run build` → subir a S3 (index.html sin caché) → invalidar CloudFront |

### Dockerfile de la API

```dockerfile
FROM public.ecr.aws/docker/library/python:3.12-slim
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.8.4 /lambda-adapter /opt/extensions/lambda-adapter
ENV PORT=8080 AWS_LWA_READINESS_CHECK_PATH=/health DATA_DIR=/app/data/precomputed
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY data/precomputed ./data/precomputed
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

La misma imagen corre en la laptop con `docker run -p 8080:8080`: lo que funciona local funciona en Lambda. Verifiquen la versión más reciente del adaptador en su repositorio antes de fijarla.

### Plantilla SAM (`template.yaml`)

| Recurso | Qué crea |
| --- | --- |
| `HttpApi` | API Gateway HTTP API, etapa `$default`, límite de tasa |
| `ApiFunction` | Lambda con la imagen del `Dockerfile`, ruta `/{proxy+}` |
| `ApiLogGroup` | Logs con retención de 14 días |
| `WebBucket` + `WebBucketPolicy` | Bucket privado; solo CloudFront puede leerlo |
| `WebOAC` | Origin Access Control para el bucket |
| `SpaRewriteFunction` | CloudFront Function que manda las rutas del SPA a `index.html` |
| `Distribution` | CloudFront con dos orígenes: web (por defecto) y API (`/v1/*`, `/health`, sin caché) |
| `MonthlyBudget` | Alerta al 80 % real y 100 % pronosticado de 10 USD (solo si se da un correo) |

Salidas: `AppUrl` (la que se comparte), `ApiUrl`, `WebBucketName`, `DistributionId`.

La función es x86\_64. Quien construya la imagen en una Mac con chip M debe usar `make docker-build` (ya pasa `--platform linux/amd64`); si no, Lambda falla con `exec format error`.

## Seguridad, costos y observabilidad

### Seguridad

| Riesgo | Control |
| --- | --- |
| Ubicación de agricultores (polígonos) | No se guardan: la API calcula y responde; el enlace compartible lleva los parámetros en la URL. El log de acceso registra ruta, código y tiempo, nunca geometrías |
| Abuso de la API | Límite de tasa en API Gateway (20 por segundo, ráfagas de 50) + validación de geometría (≤ 200 vértices, ≤ 500 ha) |
| Bucket expuesto | Bucket web con *Block Public Access*; solo CloudFront lo lee (OAC) |
| Credenciales | Nada de llaves de AWS en GitHub (OIDC). Credenciales de Earthdata solo en la laptop de DATA |
| Permisos de Lambda | Ninguno extra: los datos van en la imagen, la función no lee buckets |

### Costos

Con tráfico de demo, el costo esperado es de centavos a pocos dólares al mes: Lambda, API Gateway, S3 y CloudFront cobran por uso y este volumen cae en sus capas gratuitas o muy cerca. Lo único que cobra aunque nadie lo use es ECR (almacenamiento de imágenes) y, después, Secrets Manager. Revisen los precios vigentes en la calculadora de AWS; estas cifras no están verificadas.

Obligatorio el primer día: una **alerta de AWS Budgets** de 10 USD al correo del TL, y una regla de ciclo de vida en ECR que conserve solo las últimas 5 imágenes.

### Observabilidad

- **CloudWatch Logs**: FastAPI escribe una línea JSON por solicitud con `request_id`, ruta, `cell_id`, tiempo del motor y código de respuesta.
- **`/health`**: devuelve estado, `release` de datos y versión del código; el workflow de despliegue lo llama al final.
- **Alarma** de CloudWatch si los errores 5xx de la API superan 5 en 5 minutos (opcional en el hackathon).
- Antes de la demo: llamar `/health` para calentar Lambda y revisar que el `release` sea el esperado.

## Plan de implementación

La meta del documento maestro se mantiene: **app vacía desplegada con datos de prueba (mock) a H8**, así el primer despliegue real no ocurre en la madrugada. Los pasos 1-4 los hace TL en paralelo con el trabajo de los demás.

| Paso | Hora objetivo | Tarea | Responsable | Listo cuando |
| --- | --- | --- | --- | --- |
| 1 | H3-H4 | Cuenta AWS en us-west-2 y credenciales locales del TL | TL | `aws sts get-caller-identity` responde |
| 2 | H4-H5 | Pila `infra/github-oidc.yaml` + secreto `AWS_DEPLOY_ROLE_ARN` y variable `ALERT_EMAIL` en GitHub | TL | El rol aparece en IAM y el secreto en GitHub |
| 3 | H5-H6 | Subir al repo los archivos de despliegue (`template.yaml`, `Dockerfile`, workflows, `backend/app` esqueleto) | TL | `ci` en verde |
| 4 | H6-H8 | Primer `deploy-api` con la API de mocks (BE-002) | TL + BE | `/health` responde en `AppUrl` |
| 5 | H6-H8 | Primer `deploy-web` con el frontend de mocks | TL + FE-A | El frontend carga en `AppUrl` |
| 6 | H10-H12 | Commit de 1-3 celdas reales en `data/precomputed/` | DATA + BE | `/health` muestra el manifest real; integración 1 (G1) |
| 7 | H18 | V0 completo desplegado (G2) | TL | El flujo completo funciona en la URL pública |
| 8 | H32-H36 | Congelación, prueba de `?demo=1` sin API y ensayo | TL | La demo corre con la API apagada |

Si a H8 la API en Lambda no responde, el plan B es servir solo el frontend con `?demo=1` desde CloudFront y seguir depurando Lambda sin bloquear a FE.

### Después del hackathon

- Pipeline en ECS Fargate + EventBridge Scheduler + Secrets Manager, escribiendo en un bucket de datos con versiones.
- Celda de validación en el sur de Texas (CDL y NASS) como una celda más de los datos.
- Dominio propio y certificado en CloudFront.

## Fuentes

- [Encore: fin de AWS App Runner (anuncio del 31 de marzo de 2026)](https://encore.dev/articles/end-of-app-runner)
- [AWS: cambio de disponibilidad de App Runner](https://docs.aws.amazon.com/ja_jp/apprunner/latest/dg/apprunner-availability-change.html)
- [AWS Builder Center: FastAPI en Lambda con Lambda Web Adapter y SAM](https://dev.to/aws/deploy-fastapi-to-aws-in-60-seconds-519o)
- [AWS Lambda Web Adapter: ejemplo FastAPI](https://github.com/awslabs/aws-lambda-web-adapter/blob/main/examples/fastapi-zip)
- [React/Vite en S3 privado con CloudFront y OAC](https://dev.to/one-beyond/deploying-a-react-vite-spa-to-a-private-s3-bucket-with-cloudfront-and-oac-mhh)
- [Despliegue a AWS con GitHub OIDC](https://builder.aws.com/content/3KAFoatSaSemol4kmcNW9UC4Bi8/deploy-to-aws-with-git-hub-oidc)
- [NASA POWER en AWS Open Data (us-west-2)](https://registry.opendata.aws/nasa-power/)
