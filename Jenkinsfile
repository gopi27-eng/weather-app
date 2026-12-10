pipeline {
    agent {
        kubernetes {
            yaml """
apiVersion: v1
kind: Pod
spec:
  containers:
    - name: kaniko
      image: gcr.io/kaniko-project/executor:debug
      command: ["/busybox/cat"]
      tty: true
      volumeMounts:
        - name: kaniko-secret
          mountPath: /kaniko/.docker
    - name: git
      image: alpine/git:latest
      command: ["cat"]
      tty: true
  volumes:
    - name: kaniko-secret
      secret:
        secretName: dockerhub-kaniko
        items:
          - key: .dockerconfigjson
            path: config.json
"""
        }
    }

    environment {
        IMAGE_NAME = "gopiborra227/weather-app"
        IMAGE_TAG  = "${BUILD_NUMBER}"
        GIT_REPO   = "github.com/gopi27-eng/weather-app.git"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build & Push with Kaniko') {
            steps {
                container('kaniko') {
                    sh """
                        /kaniko/executor \
                          --context=dir://. \
                          --dockerfile=Dockerfile \
                          --destination=${IMAGE_NAME}:${IMAGE_TAG} \
                          --destination=${IMAGE_NAME}:latest
                    """
                }
            }
        }

        stage('Update Kubernetes Manifests (GitOps)') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'github-creds',
                    usernameVariable: 'GIT_USER',
                    passwordVariable: 'GIT_PASS'
                )]) {
                    container('git') {
                        sh """
                            git config user.email "jenkins@cluster.local"
                            git config user.name "Jenkins CI"
                            sed -i "s|image: ${IMAGE_NAME}.*|image: ${IMAGE_NAME}:${IMAGE_TAG}|g" k8s/weather-dashboard.yaml k8s/weather-cronjob.yaml
                            git add k8s/weather-dashboard.yaml k8s/weather-cronjob.yaml
                            git commit -m "chore(ci): bump image tag to ${IMAGE_TAG} [skip ci]" || echo "No changes"
                            git push https://\${GIT_USER}:\${GIT_PASS}@${GIT_REPO} HEAD:main
                        """
                    }
                }
            }
        }
    }
}
