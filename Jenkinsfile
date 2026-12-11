
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
    }

    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        IMAGE_NAME = 'iot-monitoring-dashboard'
        CONTAINER_NAME = 'iot-dashboard-jenkins'
        APP_PORT = '5002'
    }

    stages {

        stage('Checkout') {
            steps {
                checkout scm
                echo 'GitHub source code retrieved successfully.'
            }
        }

        stage('Python Syntax Validation') {
            steps {
                sh '''
                    docker run --rm \
                      -v "$WORKSPACE:/app" \
                      -w /app \
                      python:3.12-slim \
                      python -m py_compile \
                      agent.py app.py mqtt_service.py sensor_store.py \
                      wsgi.py tests/test_app.py tests/test_mqtt.py
                '''
            }
        }

        stage('Automated Tests') {
            steps {
                sh '''
                    docker run --rm \
                      -v "$WORKSPACE:/app" \
                      -w /app \
                      python:3.12-slim \
                      sh -c "pip install --no-cache-dir -r requirements.txt && pytest -v"
                '''
            }
        }

        stage('Docker Build') {
            steps {
                sh '''
                    docker build \
                      -t ${IMAGE_NAME}:${BUILD_NUMBER} \
                      -t ${IMAGE_NAME}:latest .
                '''
            }
        }

        stage('Deploy') {
            steps {
                sh '''
                    docker rm -f ${CONTAINER_NAME} 2>/dev/null || true

                    docker run -d \
                      --name ${CONTAINER_NAME} \
                      --restart unless-stopped \
                      -p ${APP_PORT}:5000 \
                      ${IMAGE_NAME}:${BUILD_NUMBER}
                '''
            }
        }

        stage('Verify Deployment') {
            steps {
                sh '''
                    echo "Checking IoT Dashboard..."

                    for i in $(seq 1 15); do
                        if curl -fsS http://127.0.0.1:${APP_PORT}/api/health; then
                            echo "Dashboard is available."
                            exit 0
                        fi
                        sleep 2
                    done

                    docker logs ${CONTAINER_NAME}
                    exit 1
                '''
            }
        }
    }

    post {
        success {
            echo 'CI/CD Pipeline completed successfully!'
        }

        failure {
            echo 'Pipeline failed. Check the stage logs.'
            sh 'docker logs ${CONTAINER_NAME} || true'
        }
    }
}
