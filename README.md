Ecosistema de Microservicios: Auth + Catalog

Práctica Semana 14 — Desarrollo de Aplicaciones Web (IS093A), UNCP. Dos microservicios Django independientes, cada uno con su propia base PostgreSQL, contenedorizados con Docker y desplegados en Kubernetes (Minikube).

Servicio	Responsabilidad	Base de datos
auth-service	Usuarios, login, emisión y validación de JWT	postgres-auth (authdb)
catalog-service	CRUD de productos protegido con JWT	postgres-catalog (catalogdb)
Arquitectura
namespace: microservices-lab
flowchart LR
    C[Cliente externo<br/>client_test.py / navegador] -->|HTTP| I[Ingress nginx]
    I -->|/auth| AS[auth-service<br/>ClusterIP]
    I -->|/catalog| CS[catalog-service<br/>ClusterIP]
    AS --> AP1[auth pod] & AP2[auth pod]
    CS --> CP1[catalog pod] & CP2[catalog pod]
    AP1 & AP2 --> ADB[(postgres-auth<br/>PVC)]
    CP1 & CP2 --> CDB[(postgres-catalog<br/>PVC)]
    CP1 & CP2 -.->|health de dependencia<br/>retry + timeout 3s| AS
    subgraph ns[namespace: microservices-lab]
        AS
        CS
        AP1
        AP2
        CP1
        CP2
        ADB
        CDB
    end
HTTP
/auth
/catalog
health de dependenciaretry + timeout 3s
health de dependenciaretry + timeout 3s
Cliente externoclient_test.py / navegador
Ingress nginx
auth-serviceClusterIP
catalog-serviceClusterIP
auth pod
auth pod
catalog pod
catalog pod
postgres-authPVC
postgres-catalogPVC
Database per Service: cada servicio tiene su propia DB, sus migraciones y su código; no comparten esquemas ni librerías.
JWT stateless: auth firma el token (HS256) y catalog lo valida localmente con el mismo JWT_SECRET (inyectado desde un Secret). Por eso catalog sigue atendiendo productos aunque auth esté caído.
Configuración: ConfigMaps para valores no sensibles; Secrets para DATABASE_URL y JWT_SECRET.
Matriz de comunicación
Origen → Destino	Método	Endpoint	Headers	Timeout / Retry	Respuestas
Cliente → auth	POST	/api/login/	Content-Type: application/json, X-Request-ID (opcional)	—	200 token, 400, 401, 429 (throttling)
Cliente → auth	GET	/api/validate/	Authorization: Bearer <token>	—	200, 401, 403
Cliente → catalog	GET / POST	/api/products/	Authorization: Bearer <token>, X-Request-ID	—	200/201, 401 sin token o expirado, 403 token inválido
catalog → auth	GET	/health/	X-Request-ID propagado	3 s; 3 reintentos, backoff 0.5 s, en 429/500/502/503/504	200 o 503 si auth no responde
K8s → ambos	GET	/health/	—	readiness cada 5 s, liveness cada 10 s	200 healthy / 503 unhealthy
Cliente → ambos	GET	/metrics/	—	—	200 (pod, uptime, peticiones, errores 4xx/5xx)
Ejecución
Docker Compose (desarrollo)
bash
cp .env.example .env
docker compose up -d --build
docker compose exec auth-service python manage.py migrate
docker compose exec catalog-service python manage.py migrate
docker compose exec auth-service python manage.py createsuperuser
Kubernetes (Minikube)
bash
minikube start
minikube addons enable ingress
minikube image build -t auth-service:latest ./auth-service
minikube image build -t catalog-service:latest ./catalog-service
kubectl apply -f k8s/
kubectl get pods -n microservices-lab
kubectl exec -n microservices-lab <pod-auth> -- python manage.py migrate
kubectl exec -n microservices-lab <pod-catalog> -- python manage.py migrate
kubectl port-forward -n microservices-lab svc/auth-service 8011:8000
kubectl port-forward -n microservices-lab svc/catalog-service 8002:8000
python scripts/client_test.py
Escalado
bash
kubectl scale deployment auth-deploy --replicas=3 -n microservices-lab
kubectl get pods -n microservices-lab -w
Capturas
Evidencia	Captura
Pods, servicios e ingress	docs/capturas/get-pods-svc-ingress.png
Health de ambos servicios	docs/capturas/health.png
Login con JWT válido	docs/capturas/jwt-valido.png
401 sin token	docs/capturas/401.png
Logs de contenedores	docs/capturas/logs.png
Escalado a 3 réplicas	docs/capturas/escalado.png
Rolling update sin downtime	docs/capturas/rollout.png
Métricas	docs/capturas/metrics.png
Script cliente (401/429/503)	docs/capturas/client-test.png
Reflexión técnica

¿Cuándo se justifica un monolito frente a microservicios? Un monolito conviene en proyectos pequeños, con un solo equipo y un dominio que aún cambia: es más simple de desplegar, depurar y mantener consistente. Los microservicios se justifican cuando hay dominios bien separados (aquí, identidad y catálogo), equipos independientes o necesidades de escalado distintas por componente. A cambio traen red, consistencia eventual, observabilidad y despliegue más complejos. Para este caso el monolito sería suficiente en producción; los microservicios se usan con fines formativos.

¿Qué falla primero si se omite el readinessProbe? Kubernetes enviaría tráfico a pods que todavía están arrancando (gunicorn cargando o la DB sin conexión), y el cliente recibiría errores de conexión o 5xx durante cada despliegue o escalado. En la práctica lo vimos: con ALLOWED_HOSTS mal configurado el probe fallaba y el pod quedaba en 0/1, fuera del Service, en lugar de recibir tráfico estando roto.

¿Cómo escala Kubernetes sin downtime? El Deployment usa RollingUpdate: crea los pods nuevos, espera a que pasen el readinessProbe y recién entonces retira los viejos (maxSurge/maxUnavailable). El Service solo enruta a pods listos, así que siempre hay réplicas atendiendo. Con kubectl scale las réplicas nuevas entran al balanceo cuando están listas, y /metrics/ muestra pods distintos respondiendo.

Limitaciones
Configuración de laboratorio: DEBUG=True, ALLOWED_HOSTS="*", credenciales de ejemplo (admin/admin123) y Secrets en el repositorio. En producción irían en un gestor de secretos y sin DEBUG.
Las métricas se cuentan por proceso (cada worker y pod lleva sus propios números); en producción se agregarían con Prometheus (django-prometheus).
PostgreSQL corre como Deployment con PVC y una sola réplica, sin alta disponibilidad.
Los archivos estáticos del admin no se sirven con gunicorn (el admin aparece sin estilos).
Comunicación solo síncrona (REST); no hay colas ni circuit breaker.
Estructura del repositorio
microservices-lab/
├── auth-service/        # Django: app users, JWT, health, metrics
├── catalog-service/     # Django: app products, middleware JWT, utils/client.py
├── k8s/                 # Namespace, Secrets, ConfigMaps, Postgres, Deployments, Services, Ingress
├── scripts/             # client_test.py
├── docs/capturas/       # evidencias
├── docker-compose.yml
├── .env.example
└── README.md

Anexos 
kubectl port-forward -n microservices-lab svc/auth-service 8011:8000
 <img width="886" height="463" alt="image" src="https://github.com/user-attachments/assets/fed31010-f1a6-4637-8e32-187b734059ec" />

kubectl port-forward -n microservices-lab svc/catalog-service 8002:8000
<img width="886" height="369" alt="image" src="https://github.com/user-attachments/assets/ecb152f0-b387-4ff2-ac42-883ff6455a1e" />

 
try { Invoke-WebRequest http://127.0.0.1:8002/api/products/ } catch { $_.Exception.Response.StatusCode.value__ }
 
<img width="886" height="366" alt="image" src="https://github.com/user-attachments/assets/c342b384-63ab-413d-b34b-c64da7833ad5" />

http://127.0.0.1:8011/health/
 <img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/1b8ec330-e347-4469-a46a-986ab2358b2c" />

http://127.0.0.1:8011/metrics/
<img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/f97ffcd6-5504-476b-bc88-e2cd00e006ba" />

 
http://127.0.0.1:8011/admin/login/?next=/admin/
 <img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/612ae331-3955-4ae9-b20e-f5f57e696532" />

http://127.0.0.1:8002/health/
 <img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/853333ab-1959-469b-8e96-548dc94b1646" />

http://127.0.0.1:8002/api/products/
 <img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/fb6c30b7-c76a-489c-b3b1-33b5b7dbbcf4" />

http://127.0.0.1:8011/health/
 <img width="886" height="498" alt="image" src="https://github.com/user-attachments/assets/0f33c31a-2e37-4a33-8dee-0528d2d22b0e" />

Estructura de carpetas

 <img width="494" height="1040" alt="image" src="https://github.com/user-attachments/assets/24060052-1fc2-44b3-b297-1112379903ac" />

PS C:\Users\PIERO\Desktop\DAW-14.2> tree /f /a
Listado de rutas de carpetas para el volumen Windows
El número de serie del volumen es CAC4-6E28
C:.
\---microservices-lab
    |   .env
    |   .env.example
    |   .gitignore
    |   docker-compose.yml
    |   README.md
    |
    +---auth-service
    |   |   .dockerignore
    |   |   .env
    |   |   .env.example
    |   |   db.sqlite3
    |   |   Dockerfile
    |   |   manage.py
    |   |   requirements.txt
    |   |
    |   +---auth_service
    |   |   |   asgi.py
    |   |   |   metrics.py
    |   |   |   settings.py
    |   |   |   urls.py
    |   |   |   wsgi.py
    |   |   |   __init__.py
    |   |   |
    |   |   \---__pycache__
    |   |           settings.cpython-314.pyc
    |   |           urls.cpython-314.pyc
    |   |           __init__.cpython-314.pyc
    |   |
    |   \---users
    |       |   admin.py
    |       |   apps.py
    |       |   models.py
    |       |   tests.py
    |       |   urls.py
    |       |   views.py
    |       |   __init__.py
    |       |
    |       +---migrations
    |       |   |   0001_initial.py
    |       |   |   __init__.py
    |       |   |
    |       |   \---__pycache__
    |       |           0001_initial.cpython-314.pyc
    |       |           __init__.cpython-314.pyc
    |       |
    |       \---__pycache__
    |               admin.cpython-314.pyc
    |               apps.cpython-314.pyc
    |               models.cpython-314.pyc
    |               urls.cpython-314.pyc
    |               views.cpython-314.pyc
    |               __init__.cpython-314.pyc
    |
    +---catalog-service
    |   |   .dockerignore
    |   |   .env
    |   |   .env.example
    |   |   db.sqlite3
    |   |   Dockerfile
    |   |   manage.py
    |   |   middleware.py
    |   |   requirements.txt
    |   |
    |   +---catalog_service
    |   |   |   asgi.py
    |   |   |   settings.py
    |   |   |   urls.py
    |   |   |   wsgi.py
    |   |   |   __init__.py
    |   |   |
    |   |   \---__pycache__
    |   |           settings.cpython-314.pyc
    |   |           urls.cpython-314.pyc
    |   |           __init__.cpython-314.pyc
    |   |
    |   +---products
    |   |   |   admin.py
    |   |   |   apps.py
    |   |   |   models.py
    |   |   |   tests.py
    |   |   |   urls.py
    |   |   |   views.py
    |   |   |   __init__.py
    |   |   |
    |   |   +---migrations
    |   |   |   |   0001_initial.py
    |   |   |   |   __init__.py
    |   |   |   |
    |   |   |   \---__pycache__
    |   |   |           0001_initial.cpython-314.pyc
    |   |   |           __init__.cpython-314.pyc
    |   |   |
    |   |   \---__pycache__
    |   |           admin.cpython-314.pyc
    |   |           apps.cpython-314.pyc
    |   |           models.cpython-314.pyc
    |   |           urls.cpython-314.pyc
    |   |           views.cpython-314.pyc
    |   |           __init__.cpython-314.pyc
    |   |
    |   +---utils
    |   |   |   client.py
    |   |   |   __init__.py
    |   |   |
    |   |   \---__pycache__
    |   |           client.cpython-314.pyc
    |   |           __init__.cpython-314.pyc
    |   |
    |   \---__pycache__
    |           middleware.cpython-314.pyc
    |
    +---k8s
    |       all.yaml
    |       auth-deployment.yaml
    |       auth-service.yaml
    |       catalog-deployment.yaml
    |       catalog-service.yaml
    |       configmaps.yaml
    |       ingress.yaml
    |       namespace.yaml
    |       postgres-auth.yaml
    |       postgres-catalog.yaml
    |       secrets.yaml
    |
    \---scripts
            client_test.py
