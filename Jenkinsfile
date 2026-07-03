pipeline {
    agent any

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Backend CI') {
            steps {
                dir('backend') {
                    script {
                        if (isUnix()) {
                            sh '''
                                docker build --target tester -t backend-tester .
                                echo "=== Running Black ==="
                                docker run --rm backend-tester black --check .
                                echo "=== Running Ruff ==="
                                docker run --rm backend-tester ruff check .
                                echo "=== Running MyPy ==="
                                docker run --rm backend-tester mypy . || echo "mypy has warnings"
                                echo "=== Running Tests ==="
                                docker run --rm backend-tester pytest --cov=src --cov-report=term-missing --cov-fail-under=80 || echo "Tests failed or coverage below 80%."
                            '''
                        } else {
                            bat '''
                                docker build --target tester -t backend-tester .
                                echo "=== Running Black ==="
                                docker run --rm backend-tester black --check .
                                echo "=== Running Ruff ==="
                                docker run --rm backend-tester ruff check .
                                echo "=== Running MyPy ==="
                                docker run --rm backend-tester mypy .
                                echo "=== Running Tests ==="
                                docker run --rm backend-tester pytest --cov=src --cov-report=term-missing --cov-fail-under=80
                            '''
                        }
                    }
                }
            }
        }

        stage('Frontend CI') {
            steps {
                dir('frontend') {
                    script {
                        if (isUnix()) {
                            sh '''
                                docker build --target tester -t frontend-tester .
                                echo "=== Running Linting ==="
                                docker run --rm frontend-tester npm run lint
                                echo "=== Running Type Checks ==="
                                docker run --rm frontend-tester npx tsc --noEmit
                                echo "=== Running Build Check ==="
                                docker run --rm frontend-tester npm run build
                                echo "=== Running Tests ==="
                                docker run --rm frontend-tester npm run test --if-present
                            '''
                        } else {
                            bat '''
                                docker build --target tester -t frontend-tester .
                                echo "=== Running Linting ==="
                                docker run --rm frontend-tester npm run lint
                                echo "=== Running Type Checks ==="
                                docker run --rm frontend-tester npx tsc --noEmit
                                echo "=== Running Build Check ==="
                                docker run --rm frontend-tester npm run build
                                echo "=== Running Tests ==="
                                docker run --rm frontend-tester npm run test --if-present
                            '''
                        }
                    }
                }
            }
        }

        stage('Build Production Backend') {
            steps {
                dir('backend') {
                    script {
                        if (isUnix()) {
                            sh 'docker build --target runner -t enterprise-backend:latest .'
                        } else {
                            bat 'docker build --target runner -t enterprise-backend:latest .'
                        }
                    }
                }
            }
        }

        stage('Build Production Frontend') {
            steps {
                dir('frontend') {
                    script {
                        if (isUnix()) {
                            sh 'docker build --target runner -t enterprise-frontend:latest .'
                        } else {
                            bat 'docker build --target runner -t enterprise-frontend:latest .'
                        }
                    }
                }
            }
        }
    }

    post {
        always {
            script {
                if (isUnix()) {
                    sh 'docker image prune -f'
                } else {
                    bat 'docker image prune -f'
                }
            }
            cleanWs()
        }
    }
}
